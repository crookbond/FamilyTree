import React from 'react';
import { PlanPreview as Preview, PreviewLink, PreviewPerson } from '../services/api';

const W = 160;
const H = 40;
const GAP = 70;
const ROW = 110;
const PAD = 16;

const LABEL: Record<PreviewLink['status'], string> = {
  new: 'New',
  corrected: 'Corrected',
  removed: 'Removed',
  kept: '',
};

/** Generations: parents one row above their children, spouses on the same row. */
function levels(people: PreviewPerson[], links: PreviewLink[]): Map<string, number> {
  const lv = new Map(people.map((p) => [p.id, 0]));
  for (let pass = 0; pass < people.length + 2; pass++) {
    let moved = false;
    for (const l of links) {
      const a = lv.get(l.from);
      const b = lv.get(l.to);
      if (a === undefined || b === undefined) continue;
      if (l.kind === 'parent' && b < a + 1) {
        lv.set(l.to, a + 1);
        moved = true;
      } else if (l.kind === 'spouse' && a !== b) {
        const m = Math.max(a, b);
        lv.set(l.from, m);
        lv.set(l.to, m);
        moved = true;
      }
    }
    if (!moved) break;
  }
  const min = Math.min(...Array.from(lv.values()));
  lv.forEach((v, k) => lv.set(k, v - min));
  return lv;
}

/** Each row left to right: under their parents, with spouses side by side. */
function layout(people: PreviewPerson[], links: PreviewLink[]) {
  const lv = levels(people, links);
  const rows: string[][] = [];
  people.forEach((p) => {
    const r = lv.get(p.id)!;
    (rows[r] = rows[r] || []).push(p.id);
  });
  const spouses = (id: string) =>
    links.filter((l) => l.kind === 'spouse' && (l.from === id || l.to === id)).map((l) => (l.from === id ? l.to : l.from));
  const x = new Map<string, number>();
  const width = Math.max(...rows.map((r) => (r ? r.length : 0))) * (W + GAP) - GAP;
  rows.forEach((row, r) => {
    if (!row) return;
    const parentX = (id: string) => {
      const xs = links.filter((l) => l.kind === 'parent' && l.to === id && x.has(l.from)).map((l) => x.get(l.from)!);
      return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : Infinity;
    };
    const byParents = r === 0 ? row : [...row].sort((a, b) => parentX(a) - parentX(b));
    // couples stay together: walk each spouse chain from the first person not yet placed
    const order: string[] = [];
    for (const id of byParents) {
      if (order.includes(id)) continue;
      const chain = [id];
      for (let i = 0; i < chain.length; i++) {
        for (const s of spouses(chain[i])) {
          if (row.includes(s) && !chain.includes(s) && !order.includes(s)) chain.push(s);
        }
      }
      // with two spouses or more, the shared one goes in the middle
      const hub = chain.find((c) => spouses(c).filter((s) => chain.includes(s)).length > 1);
      if (hub && chain.length === 3) {
        const others = chain.filter((c) => c !== hub);
        order.push(others[0], hub, others[1]);
      } else {
        order.push(...chain);
      }
    }
    const rowWidth = order.length * (W + GAP) - GAP;
    const start = (width - rowWidth) / 2;
    order.forEach((id, i) => x.set(id, start + i * (W + GAP)));
  });
  const y = (id: string) => lv.get(id)! * ROW;
  return { x, y, width, height: (rows.length - 1) * ROW + H };
}

const short = (s: string) => (s.length > 21 ? s.slice(0, 20) + '…' : s);

/** The plan as a small family drawing: what is new, what is corrected, what goes. */
const PlanPreview: React.FC<{ preview: Preview }> = ({ preview }) => {
  const { people, links } = preview;
  if (!people.length) return null;
  const { x, y, width, height } = layout(people, links);
  const at = (id: string) => ({ x: x.get(id)! + PAD, y: y(id) + PAD });
  const has = (id: string) => x.has(id);
  const used = new Set(links.map((l) => l.status));
  // with many changes the colours say it; words on every line would pile up
  const wordy = links.filter((l) => l.status !== 'kept').length <= 4;

  // where each parent line lands on the child: spread a little so two parents don't overlap
  const landing = (l: PreviewLink) => {
    const siblings = links.filter((k) => k.kind === 'parent' && k.to === l.to && has(k.from));
    siblings.sort((a, b) => x.get(a.from)! - x.get(b.from)!);
    const i = siblings.indexOf(l);
    return siblings.length > 1 ? (i / (siblings.length - 1) - 0.5) * 40 : 0;
  };

  return (
    <div className="plan-preview">
      <svg
        viewBox={`0 0 ${width + PAD * 2} ${height + PAD * 2}`}
        style={{ maxWidth: width + PAD * 2, minWidth: Math.min(width + PAD * 2, (width + PAD * 2) * 0.7) }}
        role="img"
        aria-label="What will change in the family tree"
      >
        {links.map((l, i) => {
          if (!has(l.from) || !has(l.to)) return null;
          const a = at(l.from);
          const b = at(l.to);
          let d: string;
          let lx: number;
          let ly: number;
          if (l.kind === 'spouse') {
            const [left, right] = a.x < b.x ? [a, b] : [b, a];
            const near = right.x - left.x <= W + GAP + 1;
            const my = left.y + H / 2;
            d = near
              ? `M${left.x + W} ${my} L${right.x} ${my}`
              : `M${left.x + W / 2} ${left.y} C${left.x + W / 2} ${left.y - 30}, ${right.x + W / 2} ${right.y - 30}, ${right.x + W / 2} ${right.y}`;
            lx = near ? (left.x + W + right.x) / 2 : (left.x + right.x + W) / 2;
            ly = near ? my - 8 : left.y - 26;
          } else {
            const sx = a.x + W / 2;
            const ex = b.x + W / 2 + landing(l);
            const mid = a.y + H + (b.y - a.y - H) / 2;
            d = `M${sx} ${a.y + H} L${sx} ${mid} L${ex} ${mid} L${ex} ${b.y}`;
            // a straight drop gets its label beside the line, not on it
            lx = Math.abs(sx - ex) < 1 ? sx + 6 : (sx + ex) / 2;
            ly = Math.abs(sx - ex) < 1 ? mid + 4 : mid - 6;
          }
          const beside = l.kind === 'parent' && Math.abs(at(l.from).x + W / 2 - (at(l.to).x + W / 2 + landing(l))) < 1;
          return (
            <g key={i} className={`pp-link pp-${l.status}`}>
              <path d={d} />
              {(wordy || l.status !== 'new') && LABEL[l.status] && (
                <text x={lx} y={ly} textAnchor={beside ? 'start' : 'middle'}>
                  {LABEL[l.status]}
                </text>
              )}
            </g>
          );
        })}
        {people.map((p) => {
          if (!has(p.id)) return null;
          const { x: px, y: py } = at(p.id);
          return (
            <g key={p.id} className={`pp-person pp-${p.status}`}>
              <title>{p.name}</title>
              <rect x={px} y={py} width={W} height={H} rx={8} />
              <text x={px + W / 2} y={py + H / 2} textAnchor="middle" dominantBaseline="central">
                {short(p.name)}
                {p.you ? ' (you)' : ''}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="pp-legend">
        {used.has('new') && <span className="pp-key pp-key-new">New</span>}
        {used.has('corrected') && <span className="pp-key pp-key-corrected">Corrected</span>}
        {used.has('removed') && <span className="pp-key pp-key-removed">Removed</span>}
        {people.some((p) => p.status === 'alone') && <span className="pp-key pp-key-alone">Left with no links</span>}
        {people.some((p) => p.status === 'deleted') && <span className="pp-key pp-key-deleted">Deleted</span>}
      </div>
    </div>
  );
};

export default PlanPreview;
