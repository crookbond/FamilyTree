import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { FamilyTree, TreePerson, treeAPI } from '../services/api';
import PersonPictures from './PersonPictures';
import './FamilyTreeGraph.css';
import { useZoomPan } from './useZoomPan';
import './MyFamily.css';

/*
 * One person's family on one screen, like a printed family tree:
 *
 *   great-great-grandparents   16 small cards
 *   great-grandparents          8 cards
 *   grandparents                4 cards
 *   parents, with their brothers and sisters (and their partners) beside them
 *   the person, brothers and sisters, cousins under their own parents
 *   the person's children, and grandchildren
 *
 * Cards shrink with each generation away from the person, up and down. Every row of
 * ancestors has twice the people of the row below, so the whole line still fits one width. Father's side on the left, mother's on the right.
 * Tap anyone to put them in the middle; tap the one in the middle for their photo & links.
 */

const UP = 4; // generations of ancestors shown
const DOWN = 2; // generations of descendants shown
const C = 140; // card width of the person in focus (and their brothers, sisters, cousins)
const G = 12; // gap between cards
const UNIT_GAP = 36; // gap between one family and the next
const V_GAP = 46; // room between rows for the lines
const PAD = 16;
const PHOTO_SHARE = 0.62; // the photo takes this much of a card's height

// Cards get smaller the further a generation is from the person, up or down:
// parents and children a little smaller, grandparents and grandchildren smaller again...
const SIZE = [1, 0.84, 0.71, 0.6, 0.5];
const cardW = (generationsAway: number) => C * SIZE[Math.min(Math.abs(generationsAway), SIZE.length - 1)];
const cardH = (w: number) => w * 1.18;

interface Placed {
  person: TreePerson;
  x: number; // left
  y: number; // top
  w: number;
  h: number;
  relation: string;
}

interface Layout {
  width: number;
  height: number;
  cards: Map<string, Placed>;
  lines: { d: string; dash?: string; kind: 'parent' | 'spouse' }[];
}

const dash = (v?: string) => (v === 'confirmed' ? undefined : v === 'pending' ? '6 4' : '2 4');

const byGender = (g: string | null | undefined, male: string, female: string, other: string) =>
  g === 'Male' ? male : g === 'Female' ? female : other;

function ancestorRelation(p: TreePerson, k: number): string {
  if (k === 1) return byGender(p.gender, 'Father', 'Mother', 'Parent');
  const great = k > 2 ? 'Great-'.repeat(k - 2) : '';
  const noun = byGender(p.gender, 'grandfather', 'grandmother', 'grandparent');
  return great ? great + noun : noun[0].toUpperCase() + noun.slice(1);
}

/** Two trees (ancestors, and the near family) as one. */
function merge(a: FamilyTree, b: FamilyTree): FamilyTree {
  const people = new Map<string, TreePerson>();
  [...a.people, ...b.people].forEach((p) => people.has(p.id) || people.set(p.id, p));
  const pl = new Map<string, FamilyTree['parentLinks'][number]>();
  [...a.parentLinks, ...b.parentLinks].forEach((l) => pl.set(`${l.parent}>${l.child}`, l));
  const sl = new Map<string, FamilyTree['spouseLinks'][number]>();
  [...a.spouseLinks, ...b.spouseLinks].forEach((l) => sl.set([l.a, l.b].sort().join('~'), l));
  return { ...a, people: [...people.values()], parentLinks: [...pl.values()], spouseLinks: [...sl.values()] };
}

export function layoutFamily(tree: FamilyTree): Layout {
  const people = new Map(tree.people.map((p) => [p.id, p]));
  const parentsOf = new Map<string, string[]>();
  const childrenOf = new Map<string, string[]>();
  const linkOf = new Map<string, string>(); // `parent>child` -> verification
  for (const l of tree.parentLinks) {
    if (!people.has(l.parent) || !people.has(l.child)) continue;
    (parentsOf.get(l.child) || parentsOf.set(l.child, []).get(l.child)!).push(l.parent);
    (childrenOf.get(l.parent) || childrenOf.set(l.parent, []).get(l.parent)!).push(l.child);
    linkOf.set(`${l.parent}>${l.child}`, l.verification);
  }
  const spousesOf = new Map<string, string[]>();
  const spouseLink = new Map<string, FamilyTree['spouseLinks'][number]>();
  for (const l of tree.spouseLinks) {
    if (!people.has(l.a) || !people.has(l.b)) continue;
    (spousesOf.get(l.a) || spousesOf.set(l.a, []).get(l.a)!).push(l.b);
    (spousesOf.get(l.b) || spousesOf.set(l.b, []).get(l.b)!).push(l.a);
    spouseLink.set([l.a, l.b].sort().join('~'), l);
  }
  // current partners first
  const partners = (id: string) =>
    (spousesOf.get(id) || []).slice().sort((a, b) => {
      const sa = spouseLink.get([id, a].sort().join('~'))?.status === 'previous' ? 1 : 0;
      const sb = spouseLink.get([id, b].sort().join('~'))?.status === 'previous' ? 1 : 0;
      return sa - sb;
    });
  const byAge = (ids: string[]) =>
    ids.slice().sort((a, b) => {
      const da = people.get(a)?.birthday || '9999';
      const db = people.get(b)?.birthday || '9999';
      return da < db ? -1 : da > db ? 1 : 0;
    });
  // father (or the first parent) first
  const orderedParents = (id: string) =>
    (parentsOf.get(id) || []).slice().sort((a, b) => {
      const rank = (x: string) => (people.get(x)?.gender === 'Male' ? 0 : people.get(x)?.gender === 'Female' ? 1 : 2);
      return rank(a) - rank(b);
    });
  const childrenOfAny = (ids: string[]) => {
    const out: string[] = [];
    ids.forEach((id) => (childrenOf.get(id) || []).forEach((c) => out.includes(c) || out.push(c)));
    return out;
  };

  const root = tree.rootId;
  const rootP = people.get(root)!;
  const relation = new Map<string, string>();
  const [p1, p2] = orderedParents(root);
  const parents = [p1, p2].filter(Boolean) as string[];

  // ---- the parents' row and the person's row, as families side by side ----
  type Unit = { members: string[]; children: string[] };
  const used = new Set<string>([root, ...parents]);
  const sideUnits = (parent: string | undefined, outerLeft: boolean): Unit[] => {
    if (!parent) return [];
    const sibs = byAge(childrenOfAny(parentsOf.get(parent) || [])).filter((s) => !used.has(s));
    sibs.forEach((s) => used.add(s));
    const units = sibs.map((s) => {
      const sp = partners(s).filter((x) => !used.has(x));
      sp.forEach((x) => used.add(x));
      const kids = byAge(childrenOf.get(s) || []).filter((c) => !used.has(c));
      kids.forEach((c) => used.add(c));
      const g = people.get(s)?.gender;
      relation.set(s, byGender(g, 'Uncle', 'Aunt', "Parent's sibling"));
      sp.forEach((x) => relation.set(x, byGender(people.get(x)?.gender, 'Uncle', 'Aunt', "Parent's sibling")));
      kids.forEach((c) => relation.set(c, 'Cousin'));
      return { members: outerLeft ? [...sp.reverse(), s] : [s, ...sp], children: kids };
    });
    return units;
  };
  const leftUnits = sideUnits(p1, true);
  const rightUnits = sideUnits(p2, false);

  const rootPartners = partners(root).filter((x) => !used.has(x));
  rootPartners.forEach((x) => used.add(x));
  const siblings = byAge(childrenOfAny(parents)).filter((s) => s !== root && !used.has(s));
  siblings.forEach((s) => used.add(s));
  const rowZero = byAge([...siblings, root]);
  rowZero.splice(rowZero.indexOf(root) + 1, 0, ...rootPartners);
  const centre: Unit = { members: parents, children: rowZero };

  parents.forEach((p) => relation.set(p, ancestorRelation(people.get(p)!, 1)));
  siblings.forEach((s) => relation.set(s, byGender(people.get(s)?.gender, 'Brother', 'Sister', 'Sibling')));
  rootPartners.forEach((s) => relation.set(s, byGender(people.get(s)?.gender, 'Husband', 'Wife', 'Partner')));
  relation.set(root, rootP.isMe ? 'You' : 'In focus');

  const units = [...leftUnits, centre, ...rightUnits];
  const rowW = (n: number, w: number) => (n ? n * w + (n - 1) * G : 0);
  const xs = new Map<string, number>(); // centre x, in the families' own frame
  // families side by side: partners on one row, their children centred under them
  const layUnits = (us: Unit[], memberW: number, childW: number, start: number) => {
    let cursor = start;
    for (const u of us) {
      const w = Math.max(rowW(u.members.length, memberW), rowW(u.children.length, childW), memberW);
      const mid = cursor + w / 2;
      u.members.forEach((id, i) =>
        xs.set(id, mid - rowW(u.members.length, memberW) / 2 + memberW / 2 + i * (memberW + G))
      );
      u.children.forEach((id, i) =>
        xs.set(id, mid - rowW(u.children.length, childW) / 2 + childW / 2 + i * (childW + G))
      );
      cursor += w + UNIT_GAP;
    }
    return cursor - UNIT_GAP - start; // total width
  };
  layUnits(units, cardW(1), cardW(0), 0);

  // ---- the person's children (with their partners) and grandchildren, centred under the person ----
  // children grouped by their other parent, in the order the partners stand
  const otherParent = (c: string) => {
    const o = (parentsOf.get(c) || []).find((x) => x !== root);
    const i = o ? rootPartners.indexOf(o) : -1;
    return i < 0 ? rootPartners.length : i;
  };
  const kids = byAge(childrenOf.get(root) || [])
    .filter((c) => !used.has(c))
    .sort((a, b) => otherParent(a) - otherParent(b));
  kids.forEach((c) => used.add(c));
  const kidUnits: Unit[] = kids.map((k) => {
    const sp = partners(k).filter((x) => !used.has(x));
    sp.forEach((x) => used.add(x));
    const gk = DOWN > 1 ? byAge(childrenOf.get(k) || []).filter((c) => !used.has(c)) : [];
    gk.forEach((c) => used.add(c));
    relation.set(k, byGender(people.get(k)?.gender, 'Son', 'Daughter', 'Child'));
    sp.forEach((x) => relation.set(x, byGender(people.get(x)?.gender, 'Son-in-law', 'Daughter-in-law', 'Child-in-law')));
    gk.forEach((c) => relation.set(c, byGender(people.get(c)?.gender, 'Grandson', 'Granddaughter', 'Grandchild')));
    return { members: [k, ...sp], children: gk };
  });
  if (kidUnits.length) {
    const couple = [root, ...rootPartners].map((id) => xs.get(id)!);
    const under = couple.reduce((a, b) => a + b, 0) / couple.length;
    const blockW = layUnits(kidUnits, cardW(1), cardW(2), 0);
    // slide the block so it sits centred under the person and their partner
    const offset = under - blockW / 2;
    kidUnits.forEach((u) => [...u.members, ...u.children].forEach((id) => xs.set(id, xs.get(id)! + offset)));
  }

  // the parents' middle goes in the middle of the page, so each side's ancestors sit above it
  const pivot =
    parents.length === 2
      ? (xs.get(p1!)! + xs.get(p2!)!) / 2
      : parents.length === 1
        ? xs.get(p1!)!
        : xs.get(root)!;
  let leftReach = 0;
  let rightReach = 0;
  xs.forEach((x) => {
    leftReach = Math.max(leftReach, pivot - x + C / 2);
    rightReach = Math.max(rightReach, x - pivot + C / 2);
  });

  // ---- ancestors, in fixed slots: each person's parents right above them ----
  const slots: (string | undefined)[][] = [[root], [p1, p2]];
  let depth = parents.length ? 1 : 0;
  for (let k = 2; k <= UP && parents.length; k++) {
    const row: (string | undefined)[] = [];
    slots[k - 1].forEach((child) => {
      const [f, m] = child ? orderedParents(child) : [];
      row.push(f, m);
    });
    if (!row.some(Boolean)) break;
    slots[k] = row;
    depth = k;
  }
  for (let k = 2; k <= depth; k++) {
    slots[k].forEach((id) => {
      if (id && !relation.has(id)) relation.set(id, ancestorRelation(people.get(id)!, k));
    });
  }

  // the ancestors make a pyramid over the parents, as wide as the oldest row needs
  let pedigreeW = 0;
  for (let k = 2; k <= depth; k++) pedigreeW = Math.max(pedigreeW, 2 ** k * (cardW(k) + G));
  const width = 2 * Math.max(leftReach, rightReach, pedigreeW / 2) + 2 * PAD;
  const shift = width / 2 - pivot;

  const cards = new Map<string, Placed>();
  const place = (id: string, cx: number, y: number, w: number) => {
    const person = people.get(id);
    if (!person || cards.has(id)) return;
    cards.set(id, { person, x: cx - w / 2, y, w, h: cardH(w), relation: relation.get(id) || '' });
  };

  let y = PAD;
  for (let k = depth; k >= 2; k--) {
    const w = cardW(k);
    const slotW = pedigreeW / 2 ** k;
    slots[k].forEach((id, i) => id && place(id, width / 2 - pedigreeW / 2 + slotW * (i + 0.5), y, w));
    y += cardH(w) + V_GAP;
  }
  const rows: [string[], number][] = [
    [units.flatMap((u) => u.members), -1],
    [units.flatMap((u) => u.children), 0],
    [kidUnits.flatMap((u) => u.members), 1],
    [kidUnits.flatMap((u) => u.children), 2],
  ];
  for (const [row, g] of rows) {
    if (!row.length) continue;
    const w = cardW(g);
    row.forEach((id) => place(id, xs.get(id)! + shift, y, w));
    y += cardH(w) + V_GAP;
  }
  const height = y - V_GAP + PAD;

  // ---- lines ----
  const lines: Layout['lines'] = [];
  for (const l of spouseLink.values()) {
    const a = cards.get(l.a);
    const b = cards.get(l.b);
    if (!a || !b || a.y !== b.y) continue;
    const [left, right] = a.x < b.x ? [a, b] : [b, a];
    if (right.x - (left.x + left.w) > UNIT_GAP + 1) continue; // only partners shown side by side
    const midY = left.y + left.h * (PHOTO_SHARE / 2 + 0.05);
    lines.push({
      d: `M${left.x + left.w},${midY} H${right.x}`,
      kind: 'spouse',
      dash: l.status === 'previous' ? '4 4' : dash(l.verification),
    });
  }
  // children grouped by the parents shown above them
  const families = new Map<string, string[]>();
  cards.forEach((c, id) => {
    const shown = (parentsOf.get(id) || []).filter((p) => cards.has(p) && cards.get(p)!.y < c.y).sort();
    if (!shown.length) return;
    const key = shown.join('|');
    (families.get(key) || families.set(key, []).get(key)!).push(id);
  });
  // families whose children share a row each get their own height for the line across,
  // so that one person's children with two partners don't merge into one line
  const rowOf = (key: string) => Math.min(...families.get(key)!.map((id) => cards.get(id)!.y));
  const crossing = new Map<number, string[]>();
  families.forEach((_, key) => {
    const overlaps = (crossing.get(rowOf(key)) || crossing.set(rowOf(key), []).get(rowOf(key))!);
    overlaps.push(key);
  });
  const lane = new Map<string, number>();
  crossing.forEach((keys) => {
    const spans = keys.map((key) => {
      const cs = [...key.split('|'), ...families.get(key)!].map((id) => cards.get(id)!);
      return { key, lo: Math.min(...cs.map((c) => c.x)), hi: Math.max(...cs.map((c) => c.x + c.w)) };
    });
    spans.sort((a, b) => a.lo - b.lo);
    const ends: number[] = []; // right end of the last span in each lane
    spans.forEach((sp) => {
      let i = ends.findIndex((e) => e < sp.lo);
      if (i < 0) i = ends.push(0) - 1;
      ends[i] = sp.hi;
      lane.set(sp.key, i);
    });
  });
  families.forEach((childIds, key) => {
    const ps = key.split('|').map((id) => cards.get(id)!);
    const kidsC = childIds.map((id) => cards.get(id)!);
    const px = ps.reduce((s, p) => s + p.x + p.w / 2, 0) / ps.length;
    const top = Math.min(...kidsC.map((k) => k.y));
    const busY = top - V_GAP / 2 + (lane.get(key) || 0) * 7;
    const [l, r] = ps.length === 2 ? (ps[0].x < ps[1].x ? [ps[0], ps[1]] : [ps[1], ps[0]]) : [ps[0], ps[0]];
    const sideBySide = ps.length === 2 && l.y === r.y && r.x - (l.x + l.w) <= UNIT_GAP + 1;
    const cxs = kidsC.map((k) => k.x + k.w / 2);
    let d = '';
    let tops: number[];
    if (sideBySide || ps.length === 1) {
      // one line down from the middle of the couple (or from the one parent)
      const fromY = sideBySide ? l.y + l.h * (PHOTO_SHARE / 2 + 0.05) : l.y + l.h;
      d = `M${px},${fromY} V${busY}`;
      tops = [px];
    } else {
      // partners apart (as the older ancestors are): a line down from each
      tops = ps.map((p) => p.x + p.w / 2);
      ps.forEach((p) => (d += ` M${p.x + p.w / 2},${p.y + p.h} V${busY}`));
    }
    const lo = Math.min(...tops, ...cxs);
    const hi = Math.max(...tops, ...cxs);
    const unconfirmed = childIds.every((c) => ps.every((p) => linkOf.get(`${p.person.id}>${c}`) !== 'confirmed'));
    if (hi - lo > 0.5) d += ` M${lo},${busY} H${hi}`;
    kidsC.forEach((k) => (d += ` M${k.x + k.w / 2},${busY} V${k.y}`));
    lines.push({ d, kind: 'parent', dash: unconfirmed ? dash(linkOf.get(`${ps[0].person.id}>${childIds[0]}`)) : undefined });
  });

  return { width, height, cards, lines };
}

interface Props {
  version?: number;
}

const MyFamily: React.FC<Props> = ({ version = 0 }) => {
  const [rootId, setRootId] = useState('me');
  const [myId, setMyId] = useState<string | null>(null);
  const [tree, setTree] = useState<FamilyTree | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [localVersion, setLocalVersion] = useState(0);
  const [picturesFor, setPicturesFor] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    // ancestors four generations up (and the person's children and grandchildren), then the near family:
    // everyone descended from the grandparents, down to the person's own generation
    Promise.all([
      treeAPI.get(rootId, UP, DOWN),
      treeAPI.get(rootId, 2, 0, { wide: true }),
    ])
      .then(([a, b]) => {
        if (cancelled) return;
        if (rootId === 'me') setMyId(a.data.rootId);
        setTree(merge(a.data, b.data));
      })
      .catch((err) => !cancelled && setError(err.response?.data?.error || 'Failed to load your family'))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [rootId, version, localVersion]);

  const layout = useMemo(() => (tree ? layoutFamily(tree) : null), [tree]);
  const scroller = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const [scrollBox, setScrollBox] = useState<HTMLDivElement | null>(null);
  const { zoom, zoomIn, zoomOut, reset } = useZoomPan(scrollBox, svgRef);
  const setScroller = useCallback((el: HTMLDivElement | null) => {
    (scroller as React.MutableRefObject<HTMLDivElement | null>).current = el;
    setScrollBox(el);
  }, []);

  // a family wider than the screen scrolls sideways: start with the person in the middle
  const centredOn = useRef<string | null>(null);
  useLayoutEffect(() => {
    const box = scroller.current;
    const svg = svgRef.current;
    const card = layout && tree && layout.cards.get(tree.rootId);
    if (!box || !svg || !card || centredOn.current === tree!.rootId) return;
    centredOn.current = tree!.rootId;
    const scale = svg.clientWidth / layout!.width;
    box.scrollLeft = (card.x + card.w / 2) * scale - box.clientWidth / 2;
  }, [layout, tree]);
  const rootPerson = tree?.people.find((p) => p.id === tree.rootId);
  const awayFromMe = Boolean(tree && myId && tree.rootId !== myId);

  const onCard = (id: string) => {
    if (tree && id === tree.rootId) setPicturesFor(id);
    else setRootId(id);
  };

  const pictured = picturesFor && tree?.people.find((p) => p.id === picturesFor);

  return (
    <div className="myfamily-container">
      <div className="tree-toolbar">
        <div className="tree-title">
          {rootPerson ? (
            <>
              Family of <strong>{rootPerson.firstName} {rootPerson.lastName}</strong>
              {loading && <span className="tree-count">loading…</span>}
            </>
          ) : (
            'My family'
          )}
        </div>
        <div className="tree-hint">Tap someone to see their family · tap the person in the middle for photo &amp; links · pinch or scroll to zoom · dashed = not yet confirmed</div>
      </div>

      {error ? (
        <div className="tree-error">{error}</div>
      ) : !layout ? (
        <div className="tree-loading">Loading your family...</div>
      ) : (
        <div
          className="myfamily-scroll"
          ref={setScroller}
        >
          <svg
            ref={svgRef}
            className="myfamily-svg"
            viewBox={`0 0 ${layout.width} ${layout.height}`}
            // at zoom 1 it fits the screen when it can, never so small that the nearest cards drop under
            // ~100px; the wheel, a pinch or the buttons make it larger or smaller from there
            style={{
              width: `calc(max(100%, ${Math.round(layout.width * 0.75)}px) * ${zoom})`,
              maxWidth: layout.width * 1.2 * zoom,
            }}
            role="img"
            aria-label={rootPerson ? `Family of ${rootPerson.firstName} ${rootPerson.lastName}` : 'Family'}
          >
            <g className="myfamily-lines">
              {layout.lines.map((l, i) => (
                <path key={i} d={l.d} className={`myfamily-line-${l.kind}`} strokeDasharray={l.dash} />
              ))}
            </g>
            {[...layout.cards.values()].map((c) => {
              const p = c.person;
              const isRoot = p.id === tree!.rootId;
              const f = c.w / C; // how much smaller than a full-size card
              return (
                <foreignObject key={p.id} x={c.x} y={c.y} width={c.w} height={c.h}>
                  <button
                    className={`myfamily-card ${isRoot ? 'is-root' : ''} ${p.isMe ? 'is-me' : ''} ${
                      p.gender === 'Female' ? 'is-f' : p.gender === 'Male' ? 'is-m' : ''
                    }`}
                    style={{ fontSize: `${Math.max(12.5 * f, 8)}px`, borderWidth: Math.max(2 * f, 1.25) }}
                    onClick={() => onCard(p.id)}
                    title={`${p.firstName} ${p.lastName}`.trim()}
                  >
                    <span className="myfamily-photo" style={{ height: `${PHOTO_SHARE * 100}%` }}>
                      {p.photoUrl ? (
                        <img src={p.photoUrl} alt="" loading="lazy" />
                      ) : (
                        <span className="myfamily-initials">{(p.firstName[0] || '?') + (p.lastName[0] || '')}</span>
                      )}
                    </span>
                    <span className="myfamily-name">
                      {p.firstName} {p.lastName}
                      {p.deceased && <span aria-label="deceased"> †</span>}
                    </span>
                    {c.relation && <span className="myfamily-relation">{c.relation}</span>}
                  </button>
                </foreignObject>
              );
            })}
          </svg>
        </div>
      )}

      {pictured && (
        <PersonPictures
          personId={pictured.id}
          name={`${pictured.firstName} ${pictured.lastName}`.trim()}
          onClose={() => setPicturesFor(null)}
          onChanged={() => setLocalVersion((v) => v + 1)}
        />
      )}
      {layout && (
        <div className="zoom-buttons" role="group" aria-label="Zoom">
          <button onClick={zoomIn} aria-label="Zoom in" title="Zoom in (or scroll the mouse wheel, or pinch)">+</button>
          <button onClick={zoomOut} aria-label="Zoom out" title="Zoom out">−</button>
          {Math.abs(zoom - 1) > 0.01 && (
            <button onClick={reset} aria-label="Reset zoom" title="Back to the normal size" className="zoom-reset">
              {Math.round(zoom * 100)}%
            </button>
          )}
        </div>
      )}
      {awayFromMe && (
        <button className="btn-back-me" onClick={() => setRootId(myId!)}>
          ⌂ Back to me
        </button>
      )}
    </div>
  );
};

export default MyFamily;
