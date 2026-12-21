import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import ReactFlow, {
  Node,
  Edge,
  Controls,
  Background,
  MarkerType,
  Position,
  Handle,
  NodeProps,
  ReactFlowProvider,
  useReactFlow,
  Viewport,
  EdgeProps,
  BaseEdge,
} from 'reactflow';
import 'reactflow/dist/style.css';
import { FamilyTree, TreePerson, treeAPI } from '../services/api';
import PersonPictures from './PersonPictures';
import './FamilyTreeGraph.css';

/*
 * One endless canvas: scroll (or drag) down for younger generations, sideways for the other
 * branches, up for older ones. More ancestors and their families load as you near the top,
 * more descendants (if a huge family was cut short) as you near the bottom. Tap anyone to
 * centre on them; one "Back to me" returns.
 */

interface Query {
  rootId: string;
  up: number;
  limit: number;
}

const START_UP = 2;
const MAX_UP = 12;
const START_LIMIT = 1500;
const MAX_LIMIT = 6000;

// Trees already fetched in this session, until something in the family changes
// (Dashboard bumps `version` after every add or edit, which empties this).
const treeCache = new Map<string, FamilyTree>();
const inFlight = new Map<string, Promise<FamilyTree>>(); // the same tree asked for twice = one request
let cacheVersion = -1;

const keyOf = (q: Query) => `${q.rootId}|${q.up}|${q.limit}`;

function fetchTree(q: Query): Promise<FamilyTree> {
  const key = keyOf(q);
  const cached = treeCache.get(key);
  if (cached) return Promise.resolve(cached);
  let p = inFlight.get(key);
  if (!p) {
    p = treeAPI.get(q.rootId, q.up, 'all', { wide: true, limit: q.limit }).then(({ data }) => {
      treeCache.set(key, data);
      treeCache.set(keyOf({ ...q, rootId: data.rootId }), data);
      return data;
    });
    inFlight.set(key, p);
    p.finally(() => inFlight.delete(key)).catch(() => undefined);
  }
  return p;
}

const NODE_W = 150;
const GAP = 24;
const SLOT = NODE_W + GAP;
const ROW = 180;
const NODE_H = 110;

// A person box: parent lines leave the bottom and arrive at the top; marriage lines join the
// sides at the height of the photo, so spouses on one row are linked by a level line.
const SIDE = { top: 36, opacity: 0 };
const PersonNode: React.FC<NodeProps<{ label: React.ReactNode }>> = ({ data }) => (
  <>
    <Handle type="target" position={Position.Top} />
    {data.label}
    <Handle type="source" position={Position.Bottom} />
    <Handle type="source" position={Position.Right} id="rs" style={SIDE} />
    <Handle type="target" position={Position.Left} id="lt" style={SIDE} />
  </>
);
const nodeTypes = { person: PersonNode };

/** Colours for families' lines, so neighbouring families read apart (pink is kept for marriages). */
const FAMILY_COLOURS = ['#5a67d8', '#2f855a', '#c05621', '#2b6cb0', '#805ad5', '#2c7a7b', '#b7791f', '#c53030'];
const HOP = 5;

/**
 * A parent-to-child line drawn like a circuit wire: down from the parent, along its family's own
 * height, down to the child. Where it crosses another family's line it jumps over it.
 */
const FamilyEdge: React.FC<EdgeProps> = ({ sourceX, sourceY, targetX, targetY, markerEnd, style, data }) => {
  // a box taller than usual (a long name) pushes its own line down, never above its bottom edge
  const busY = Math.min(Math.max(data?.busY ?? (sourceY + targetY) / 2, sourceY + 6), targetY - 8);
  const dir = targetX >= sourceX ? 1 : -1;
  const hops: number[] = (data?.jumps || [])
    .filter((x: number) => (x - sourceX) * dir > HOP + 2 && (targetX - x) * dir > HOP + 2)
    .sort((m: number, n: number) => (m - n) * dir);
  let d = `M ${sourceX} ${sourceY} V ${busY}`;
  hops.forEach((x) => {
    d += ` H ${x - HOP * dir} A ${HOP} ${HOP} 0 0 ${dir > 0 ? 1 : 0} ${x + HOP * dir} ${busY}`;
  });
  d += ` H ${targetX} V ${targetY}`;
  return <BaseEdge path={d} markerEnd={markerEnd} style={style} />;
};

const edgeTypes = { family: FamilyEdge };

/**
 * Each family (a child's set of parents) gets a lane in the gap below the parents' row. Families
 * whose lines would overlap sideways get different lanes. Returns the turning height for each family.
 */
function familyLanes(links: { parent: string; child: string }[], pos: Map<string, { x: number; y: number }>) {
  const parentsOf = new Map<string, string[]>();
  links.forEach((l) => parentsOf.set(l.child, [...(parentsOf.get(l.child) || []), l.parent]));
  const fams = new Map<string, { row: number; left: number; right: number }>();
  parentsOf.forEach((parents, child) => {
    const key = [...parents].sort().join('+');
    const pts = [...parents, child].map((id) => pos.get(id)).filter(Boolean) as { x: number; y: number }[];
    if (!pts.length) return;
    const row = Math.min(...parents.map((id) => pos.get(id)?.y ?? Infinity));
    const xs = pts.map((q) => q.x + NODE_W / 2);
    const f = fams.get(key);
    fams.set(key, {
      row: f ? Math.min(f.row, row) : row,
      left: Math.min(f?.left ?? Infinity, ...xs),
      right: Math.max(f?.right ?? -Infinity, ...xs),
    });
  });
  const busY = new Map<string, number>();
  const byRow = new Map<number, [string, { left: number; right: number }][]>();
  fams.forEach((f, key) => byRow.set(f.row, [...(byRow.get(f.row) || []), [key, f]]));
  byRow.forEach((list, row) => {
    list.sort((a, b) => a[1].left - b[1].left);
    const laneEnds: number[] = [];
    const lane = new Map<string, number>();
    list.forEach(([key, f]) => {
      let i = laneEnds.findIndex((end) => end + 12 < f.left);
      if (i < 0) i = laneEnds.length;
      laneEnds[i] = f.right;
      lane.set(key, i);
    });
    const gapTop = row + NODE_H;
    const gap = ROW - NODE_H - 8; // keep clear of the arrowheads
    lane.forEach((i, key) => busY.set(key, gapTop + (gap * (i + 1)) / (laneEnds.length + 1)));
  });
  // colours in reading order, row by row and left to right, so neighbours differ
  const colour = new Map<string, string>();
  [...fams.entries()]
    .sort((m, n) => m[1].row - n[1].row || m[1].left - n[1].left)
    .forEach(([key], i) => colour.set(key, FAMILY_COLOURS[i % FAMILY_COLOURS.length]));
  const keyOf = (child: string) => [...(parentsOf.get(child) || [])].sort().join('+');

  // every family's upright pieces: parents dropping to its height, its height dropping to the children
  const centre = (id: string) => (pos.get(id)?.x ?? 0) + NODE_W / 2;
  const uprights: { key: string; x: number; top: number; bottom: number }[] = [];
  parentsOf.forEach((parents, child) => {
    const key = keyOf(child);
    const y = busY.get(key);
    if (y === undefined) return;
    parents.forEach((pa) => uprights.push({ key, x: centre(pa), top: (pos.get(pa)?.y ?? 0) + NODE_H, bottom: y }));
    uprights.push({ key, x: centre(child), top: y, bottom: pos.get(child)?.y ?? 0 });
  });
  /** where a family's sideways piece crosses another family's upright one */
  const jumps = (key: string) => {
    const y = busY.get(key)!;
    return uprights.filter((u) => u.key !== key && u.top < y - 1 && u.bottom > y + 1).map((u) => u.x);
  };
  return { busY, colour, keyOf, jumps };
}

const byBirth = (a?: TreePerson, b?: TreePerson) =>
  (a?.birthday || '9999').localeCompare(b?.birthday || '9999');

/**
 * Generations in rows. Every branch is laid out top-down as a tidy tree: a person with their
 * partners, their children centred underneath. The topmost ancestors' branches sit side by side,
 * father's side first, so uncles, aunts and cousins spread out sideways.
 */
function layout(tree: FamilyTree): Map<string, { x: number; y: number }> {
  const people = new Map(tree.people.map((p) => [p.id, p]));
  const parents = new Map<string, string[]>();
  const children = new Map<string, string[]>();
  const partners = new Map<string, string[]>();
  const addPartner = (a: string, b: string) => {
    const list = partners.get(a) || [];
    if (!list.includes(b)) partners.set(a, [...list, b]);
  };
  tree.parentLinks.forEach(({ parent, child }) => {
    if (!people.has(parent) || !people.has(child)) return;
    parents.set(child, [...(parents.get(child) || []), parent]);
    children.set(parent, [...(children.get(parent) || []), child]);
  });
  tree.spouseLinks.forEach(({ a, b }) => {
    if (people.has(a) && people.has(b)) {
      addPartner(a, b);
      addPartner(b, a);
    }
  });
  children.forEach((kids) =>
    kids.forEach((k) => {
      const ps = parents.get(k) || [];
      ps.forEach((p) => ps.forEach((q) => p !== q && addPartner(p, q)));
    })
  );
  const gen = (id: string) => people.get(id)!.generation;
  const isMale = (id: string) => people.get(id)?.gender === 'Male';

  // Order of branches: by the path from the root up to each ancestor, father's side first
  // ("A" sorts before "M", so FF.. comes before FM.. before MF..)
  const lineage = new Map<string, string>();
  const walk = (id: string, path: string) => {
    if (lineage.has(id)) return;
    lineage.set(id, path);
    (parents.get(id) || []).forEach((p) => walk(p, path + (isMale(p) ? 'A' : 'M')));
  };
  walk(tree.rootId, '');

  const hasParents = (id: string) => (parents.get(id) || []).length > 0;
  const tops = tree.people
    .map((p) => p.id)
    .filter((id) => !hasParents(id) && !(partners.get(id) || []).some(hasParents))
    .sort((a, b) => {
      const la = lineage.get(a);
      const lb = lineage.get(b);
      if (la !== undefined && lb !== undefined) return la.localeCompare(lb);
      if (la !== undefined) return -1;
      if (lb !== undefined) return 1;
      return gen(a) - gen(b) || byBirth(people.get(a), people.get(b));
    });

  const taken = new Set<string>();
  const units = new Map<string, string[]>();
  const kidsOf = new Map<string, string[]>();
  const widths = new Map<string, number>();

  // Decide each unit (person + partners) and its children once, depth first,
  // so measuring and placing always agree.
  const build = (id: string): number => {
    const unit = [id, ...(partners.get(id) || []).filter((p) => !taken.has(p) && gen(p) === gen(id))];
    unit.forEach((m) => taken.add(m));
    const kids = [...new Set(unit.flatMap((m) => children.get(m) || []))]
      .filter((c) => !taken.has(c) && gen(c) === gen(id) + 1)
      .sort((a, b) => byBirth(people.get(a), people.get(b)));
    kids.forEach((k) => taken.add(k));
    units.set(id, unit);
    kidsOf.set(id, kids);
    const below = kids.reduce((sum, k) => sum + build(k), 0);
    const w = Math.max(unit.length * SLOT, below);
    widths.set(id, w);
    return w;
  };
  const pos = new Map<string, { x: number; y: number }>();
  const place = (id: string, left: number) => {
    const unit = units.get(id)!;
    const w = widths.get(id)!;
    const unitLeft = left + (w - unit.length * SLOT) / 2;
    unit.forEach((m, i) => pos.set(m, { x: unitLeft + i * SLOT, y: gen(id) * ROW }));
    const kids = kidsOf.get(id)!;
    const below = kids.reduce((sum, k) => sum + widths.get(k)!, 0);
    let cursor = left + (w - below) / 2;
    kids.forEach((k) => {
      place(k, cursor);
      cursor += widths.get(k)!;
    });
  };

  let cursor = 0;
  tops.forEach((t) => {
    if (taken.has(t)) return;
    const w = build(t);
    place(t, cursor);
    cursor += w + SLOT;
  });
  // anyone not reached (unusual links): end of their row
  const rowEnd = new Map<number, number>();
  pos.forEach((p, id) => rowEnd.set(gen(id), Math.max(rowEnd.get(gen(id)) ?? -Infinity, p.x)));
  tree.people
    .filter((p) => !pos.has(p.id))
    .forEach((p) => {
      const x = (rowEnd.get(p.generation) ?? -SLOT) + SLOT;
      rowEnd.set(p.generation, x);
      pos.set(p.id, { x, y: p.generation * ROW });
    });
  return pos;
}

const dash = (v?: string) => (v === 'confirmed' ? undefined : v === 'pending' ? '6 4' : '2 4');

interface Props {
  version?: number;
}

const TreeCanvas: React.FC<Props> = ({ version = 0 }) => {
  const flow = useReactFlow();
  const canvasRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState<Query>({ rootId: 'me', up: START_UP, limit: START_LIMIT });
  const [tree, setTree] = useState<FamilyTree | null>(null);
  const [myId, setMyId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [moved, setMoved] = useState(false);
  const [localVersion, setLocalVersion] = useState(0);
  // where the anchor person sat on screen before more loaded, so the view doesn't jump
  const anchor = useRef<{ id: string; screen: { x: number; y: number } } | null>(null);

  if (cacheVersion !== version) {
    // (localVersion below handles changes made from the photo panel)
    treeCache.clear();
    inFlight.clear();
    cacheVersion = version;
  }

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    fetchTree(query)
      .then((data) => {
        if (cancelled) return;
        if (query.rootId === 'me') setMyId(data.rootId);
        setTree(data);
      })
      .catch((err) => !cancelled && setError(err.response?.data?.error || 'Failed to load family tree'))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [query, localVersion, version]);

  const positions = useMemo(() => (tree ? layout(tree) : new Map<string, { x: number; y: number }>()), [tree]);

  const { nodes: baseNodes, edges } = useMemo(() => {
    if (!tree) return { nodes: [] as Node[], edges: [] as Edge[] };
    const nodes: Node[] = tree.people.map((p) => {
      const isRoot = p.id === tree.rootId;
      const years = [p.birthday?.slice(0, 4), p.deathDate?.slice(0, 4)].filter(Boolean).join('–');
      return {
        id: p.id,
        type: 'person',
        position: positions.get(p.id) || { x: 0, y: 0 },
        sourcePosition: Position.Bottom,
        targetPosition: Position.Top,
        style: { width: NODE_W, padding: 0, border: 'none', background: 'transparent' },
        data: {
          label: (
            <div
              className={`tree-node-content ${isRoot ? 'tree-node-root' : ''} ${p.isMe ? 'tree-node-me' : ''} ${
                p.photoKind === 'ai' || p.photoKind === 'mine-ai' ? 'tree-node-ai' : ''
              } ${
                p.gender === 'Female' ? 'tree-node-f' : p.gender === 'Male' ? 'tree-node-m' : ''
              }`}
            >
              <div className="tree-node-avatar">
                {p.photoUrl ? (
                  <img src={p.photoUrl} alt={p.firstName} />
                ) : (
                  <div className="tree-node-initials">{(p.firstName[0] || '?') + (p.lastName[0] || '')}</div>
                )}
              </div>
              <div className="tree-node-name">
                {p.firstName} {p.lastName}
                {p.deceased && (
                  <span className="tree-node-deceased" title="Deceased" aria-label="deceased">
                    {' '}†
                  </span>
                )}
              </div>
              {years && <div className="tree-node-date">{years}</div>}
              {p.isMe && <div className="tree-node-badge">You</div>}
            </div>
          ),
        },
      };
    });
    const edges: Edge[] = [
      ...tree.spouseLinks.map((l) => {
        // left spouse's right side to the right spouse's left side
        const [left, right] = (positions.get(l.a)?.x ?? 0) <= (positions.get(l.b)?.x ?? 0) ? [l.a, l.b] : [l.b, l.a];
        return {
        id: `s-${l.a}-${l.b}`,
        source: left,
        target: right,
        sourceHandle: 'rs',
        targetHandle: 'lt',
        type: 'straight',
        style: {
          stroke: '#f687b3',
          strokeWidth: 2,
          strokeDasharray: l.status === 'previous' ? '4 4' : dash(l.verification),
        },
        };
      }),
    ];
    return { nodes, edges };
  }, [tree, positions]);

  // everyone stays where the layout puts them
  const nodes = baseNodes;

  // parent lines, one colour and turning height per family
  const allEdges = useMemo(() => {
    if (!tree) return edges;
    const at = new Map(nodes.map((n) => [n.id, n.position]));
    const lanes = familyLanes(tree.parentLinks, at);
    const parentEdges: Edge[] = tree.parentLinks.map((l) => {
      const key = lanes.keyOf(l.child);
      const stroke = lanes.colour.get(key) || '#667eea';
      return {
        id: `p-${l.parent}-${l.child}`,
        source: l.parent,
        target: l.child,
        type: 'family',
        data: { busY: lanes.busY.get(key), jumps: lanes.jumps(key) },
        markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: stroke },
        style: { stroke, strokeWidth: 2.25, strokeDasharray: dash(l.verification) },
      };
    });
    return [...parentEdges, ...edges];
  }, [tree, nodes, edges]);

  const centreOn = useCallback(
    (id: string, duration = 0) => {
      const p = positions.get(id);
      const el = canvasRef.current;
      if (!p || !el) return;
      const zoom = el.clientWidth < 640 ? 0.75 : 1;
      flow.setViewport(
        { x: el.clientWidth / 2 - (p.x + NODE_W / 2) * zoom, y: el.clientHeight * 0.4 - (p.y + NODE_H / 2) * zoom, zoom },
        { duration }
      );
    },
    [positions, flow]
  );

  // After new data: keep the anchor person where they were on screen, or centre on the root
  useLayoutEffect(() => {
    if (!tree) return;
    const a = anchor.current;
    anchor.current = null;
    if (a && positions.has(a.id)) {
      const p = positions.get(a.id)!;
      const zoom = flow.getZoom();
      flow.setViewport({ x: a.screen.x - p.x * zoom, y: a.screen.y - p.y * zoom, zoom });
    } else {
      centreOn(tree.rootId);
    }
  }, [tree, positions, flow, centreOn]);

  const loadMore = useCallback(
    (change: Partial<Query>) => {
      if (!tree) return;
      const p = positions.get(tree.rootId);
      if (p) {
        const vp = flow.getViewport();
        anchor.current = { id: tree.rootId, screen: { x: p.x * vp.zoom + vp.x, y: p.y * vp.zoom + vp.y } };
      }
      setQuery((q) => ({ ...q, ...change }));
    },
    [tree, positions, flow]
  );

  // Near the top: more ancestors (and their families, which also widens the tree sideways).
  // Near the bottom of a family that was cut short: more below.
  const onMoveEnd = useCallback(
    (_: unknown, vp: Viewport) => {
      setMoved(true);
      const el = canvasRef.current;
      if (!tree || loading || !el || positions.size === 0) return;
      const top = -vp.y / vp.zoom;
      const bottom = (el.clientHeight - vp.y) / vp.zoom;
      const ys = [...positions.values()].map((p) => p.y);
      if (top < Math.min(...ys) + ROW && tree.moreAbove && query.up < MAX_UP) {
        loadMore({ up: Math.min(MAX_UP, query.up + 2) });
      } else if (bottom > Math.max(...ys) && tree.truncatedBelow && query.limit < MAX_LIMIT) {
        loadMore({ limit: Math.min(MAX_LIMIT, query.limit + 1500) });
      }
    },
    [tree, loading, positions, query.up, query.limit, loadMore]
  );

  // Tap someone to centre on them; tap the one in the centre for their photo & links
  const [picturesFor, setPicturesFor] = useState<TreePerson | null>(null);
  const onNodeClick = useCallback(
    (_: React.MouseEvent, node: Node) => {
      if (tree && node.id === tree.rootId) {
        setPicturesFor(tree.people.find((p) => p.id === node.id) || null);
        return;
      }
      setMoved(true);
      setQuery({ rootId: node.id, up: START_UP, limit: START_LIMIT });
    },
    [tree]
  );


  const backToMe = () => {
    setMoved(false);
    const mine = { rootId: myId || 'me', up: START_UP, limit: START_LIMIT };
    if (tree && myId && tree.rootId === myId && keyOf(mine) === keyOf(query)) {
      centreOn(myId, 300); // same tree: just glide back
    } else {
      setQuery(mine);
    }
  };

  const rootPerson = tree?.people.find((p) => p.id === tree.rootId);
  const showBack = moved || Boolean(tree && myId && tree.rootId !== myId);

  return (
    <div className="tree-container">
      <div className="tree-toolbar">
        <div className="tree-title">
          {rootPerson ? (
            <>
              Family of <strong>{rootPerson.firstName} {rootPerson.lastName}</strong>
              <span className="tree-count">
                {tree!.people.length} people{loading ? ' · loading more…' : ''}
              </span>
            </>
          ) : (
            'Family tree'
          )}
        </div>
        <div className="tree-hint">
          Drag to move · scroll or pinch to zoom · tap someone to centre on them, tap again for photo &amp; links · dashed = not yet confirmed
        </div>
      </div>

      {error ? (
        <div className="tree-error">{error}</div>
      ) : !tree ? (
        <div className="tree-loading">Loading family tree...</div>
      ) : (
        <div className="tree-canvas" ref={canvasRef}>
          <ReactFlow
            nodes={nodes}
            edges={allEdges}
            nodeTypes={nodeTypes}
            edgeTypes={edgeTypes}
            onNodeClick={onNodeClick}
            onMoveEnd={onMoveEnd}
            nodesDraggable={false}
            nodesConnectable={false}
            elementsSelectable={false}
            zoomOnScroll // the mouse wheel zooms on the pointer; dragging moves the tree
            zoomOnPinch
            minZoom={0.1}
            maxZoom={2.5}
            onlyRenderVisibleElements
            attributionPosition="bottom-left"
          >
            <Background />
            <Controls showInteractive={false} showFitView={false} />
          </ReactFlow>
          {picturesFor && (
            <PersonPictures
              personId={picturesFor.id}
              name={(() => {
                const p = tree?.people.find((x) => x.id === picturesFor.id) || picturesFor; // fresh after a rename
                return `${p.firstName} ${p.lastName}`.trim();
              })()}
              onClose={() => setPicturesFor(null)}
              onChanged={() => {
                treeCache.clear();
                inFlight.clear();
                if (tree) {
                  const p = positions.get(tree.rootId);
                  if (p) {
                    const vp = flow.getViewport();
                    anchor.current = { id: tree.rootId, screen: { x: p.x * vp.zoom + vp.x, y: p.y * vp.zoom + vp.y } };
                  }
                }
                setLocalVersion((v) => v + 1);
              }}
            />
          )}
          {showBack && (
            <button className="btn-back-me" onClick={backToMe}>
              ⌂ Back to me
            </button>
          )}
        </div>
      )}
    </div>
  );
};

const FamilyTreeGraph: React.FC<Props> = (props) => (
  <ReactFlowProvider>
    <TreeCanvas {...props} />
  </ReactFlowProvider>
);

export default FamilyTreeGraph;
