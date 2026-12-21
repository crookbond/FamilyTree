"""
Kinship engine: walks family relations through the graph and names them.

Everything here is exact graph logic; nothing is guessed. The sentence understanding
(services/assistant.py) only turns words into kin codes (see services/kin_terms.py).

    resolve(anchor, "FB+")   -> father's elder brothers, each with the relation as it really is
    relate(a, b)             -> the kin code of b as seen from a, e.g. ["M", "Z", "H"] (mausa)
    name(["F", "B+"], "hi")  -> "ताऊ"
"""
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Dict, Iterable, List, Optional, Set, Tuple

from services import kin_terms

TOKEN_RE = re.compile(r'([hs]?)([FMPSDCHWEBZG])([+-]?)')
LETTERS = {
    'F': ('parent', 'M'), 'M': ('parent', 'F'), 'P': ('parent', None),
    'S': ('child', 'M'), 'D': ('child', 'F'), 'C': ('child', None),
    'H': ('spouse', 'M'), 'W': ('spouse', 'F'), 'E': ('spouse', None),
    'B': ('sibling', 'M'), 'Z': ('sibling', 'F'), 'G': ('sibling', None),
}
LETTER_FOR = {(rel, sex): letter for letter, (rel, sex) in LETTERS.items()}
MAX_DEPTH = 12


@dataclass(frozen=True)
class Step:
    rel: str            # parent | child | spouse | sibling
    sex: Optional[str]  # 'M' | 'F' | None (either)
    age: str = ''       # '+' elder | '-' younger (siblings only)
    mod: str = ''       # 'h' half (siblings) | 's' step

    @property
    def code(self) -> str:
        return self.mod + LETTER_FOR[(self.rel, self.sex)] + self.age


def parse_code(code: str) -> List[Step]:
    """'FB+W' -> [father, elder brother, wife]. Raises ValueError for anything else."""
    code = (code or '').strip()
    steps, pos = [], 0
    for m in TOKEN_RE.finditer(code):
        if m.start() != pos:
            break
        mod, letter, age = m.groups()
        rel, sex = LETTERS[letter]
        if age and rel != 'sibling':
            raise ValueError(f'"{age}" (elder/younger) only goes on a sibling step: {code}')
        if mod == 'h' and rel != 'sibling':
            raise ValueError(f'"h" (half) only goes on a sibling step: {code}')
        if mod == 's' and rel == 'spouse':
            raise ValueError(f'a spouse step cannot be "step": {code}')
        steps.append(Step(rel, sex, age, mod))
        pos = m.end()
    if pos != len(code) or not steps:
        raise ValueError(f'Not a kin code: {code!r}')
    return steps


def tokens_of(code: str) -> List[str]:
    return [s.code for s in parse_code(code)]


def sex_of(value) -> Optional[str]:
    v = (value or '').strip().lower()
    if v in ('m', 'male', 'man', 'boy'):
        return 'M'
    if v in ('f', 'female', 'woman', 'girl'):
        return 'F'
    return None


def _birth_key(birthday) -> Optional[str]:
    b = (birthday or '').strip()
    if not re.match(r'^\d{4}', b):
        return None
    return (b + '-99-99')[:10] if len(b) < 10 else b[:10]


# ---- names ----------------------------------------------------------------------
_DEVANAGARI = {
    'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'ee', 'उ': 'u', 'ऊ': 'oo', 'ऋ': 'ri', 'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au',
    'ा': 'aa', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'ृ': 'ri', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au',
    'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'n', 'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'n',
    'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh', 'ण': 'n', 'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n',
    'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm', 'य': 'y', 'र': 'r', 'ल': 'l', 'व': 'v', 'श': 'sh',
    'ष': 'sh', 'स': 's', 'ह': 'h', 'ं': 'n', 'ँ': 'n', 'ः': 'h', '़': '', 'ड़': 'r', 'ढ़': 'rh', 'क़': 'q', 'ज़': 'z', 'फ़': 'f',
}
_VOWEL_SIGNS = set('ािीुूृेैोौ')
_INDEPENDENT_VOWELS = set('अआइईउऊऋएऐओऔ')


def romanize(text: str) -> str:
    """Rough Devanagari -> Latin, enough to match रमेश with Ramesh."""
    out, chars = [], list(unicodedata.normalize('NFC', text or ''))
    for i, ch in enumerate(chars):
        if ch == '्':
            continue
        roman = _DEVANAGARI.get(ch)
        if roman is None:
            out.append(ch)
            continue
        out.append(roman)
        consonant = ch not in _VOWEL_SIGNS and ch not in _INDEPENDENT_VOWELS and ch not in 'ंँः़'
        nxt = chars[i + 1] if i + 1 < len(chars) else ''
        if consonant and nxt not in _VOWEL_SIGNS and nxt != '्' and nxt and nxt != ' ' and nxt not in 'ंँ':
            out.append('a')  # inherent vowel, dropped at the end of a word
    return ''.join(out)


def normalize_name(text: str) -> str:
    t = romanize(text or '').lower()
    t = unicodedata.normalize('NFKD', t)
    t = ''.join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r'[^a-z0-9 ]+', ' ', t)
    t = t.replace('aa', 'a').replace('ee', 'i').replace('oo', 'u').replace('w', 'v')
    return re.sub(r'\s+', ' ', t).strip()


def name_score(person: dict, query: str) -> float:
    """How well a person's name matches what the user typed (0..1)."""
    q = normalize_name(query)
    if not q:
        return 0.0
    first, last = normalize_name(person.get('firstName')), normalize_name(person.get('lastName'))
    full = f'{first} {last}'.strip()
    if q in (full, first):
        return 1.0
    words = q.split()
    if len(words) > 1 and all(w in full.split() for w in words):
        return 0.97
    best = max(SequenceMatcher(None, q, first).ratio(), SequenceMatcher(None, q, full).ratio())
    if len(words) > 1:
        best = max(best, SequenceMatcher(None, words[0], first).ratio() * 0.9)
    return best


def display_name(person: dict) -> str:
    return ' '.join(x for x in [person.get('firstName'), person.get('lastName')] if x).strip() or '(no name)'


# ---- the graph ----------------------------------------------------------------
class KinGraph:
    """The family graph, loaded lazily around the people a question touches."""

    def __init__(self, driver, database: str):
        self.driver, self.database = driver, database
        self.nodes: Dict[str, dict] = {}
        self.par: Dict[str, Set[str]] = {}
        self.chi: Dict[str, Set[str]] = {}
        self.spo: Dict[str, Dict[str, str]] = {}
        self.loaded: Set[str] = set()
        self.queries = 0

    _FIELDS = '.id, .firstName, .lastName, .gender, .birthday, .isPrivate, .claimedBy'

    def load(self, ids: Iterable[str]):
        todo = [i for i in dict.fromkeys(ids) if i and i not in self.loaded]
        if not todo:
            return
        self.queries += 1
        with self.driver.session(database=self.database) as s:
            rows = s.run(f"""
                MATCH (p:Person) WHERE p.id IN $ids
                OPTIONAL MATCH (p)-[r:PARENT_OF|SPOUSE_OF]-(q:Person)
                RETURN p {{{self._FIELDS}}} AS p,
                       collect(CASE WHEN r IS NULL THEN NULL ELSE
                               {{type: type(r), out: startNode(r) = p, status: r.status,
                                 q: q {{{self._FIELDS}}}}} END) AS rels
                """, ids=todo).data()
        for row in rows:
            pid = row['p']['id']
            self._node(row['p'])
            par, chi, spo = self.par.setdefault(pid, set()), self.chi.setdefault(pid, set()), self.spo.setdefault(pid, {})
            for r in row['rels']:
                q = self._node(r['q'])
                if r['type'] == 'SPOUSE_OF':
                    spo[q] = r['status'] or 'current'
                elif r['out']:
                    chi.add(q)
                else:
                    par.add(q)
        for i in todo:
            self.loaded.add(i)
            self.par.setdefault(i, set()), self.chi.setdefault(i, set()), self.spo.setdefault(i, {})

    def _node(self, n: dict) -> str:
        if n['id'] not in self.nodes:
            self.nodes[n['id']] = {**n, 'sex': sex_of(n.get('gender')), 'born': _birth_key(n.get('birthday'))}
        return n['id']

    def person(self, pid: str) -> dict:
        if pid not in self.nodes:
            self.load([pid])
        return self.nodes.get(pid, {})

    def parents(self, x):
        self.load([x])
        return self.par.get(x, set())

    def children(self, x):
        self.load([x])
        return self.chi.get(x, set())

    def spouses(self, x):
        self.load([x])
        return self.spo.get(x, {})

    def sex(self, x):
        return self.person(x).get('sex')

    def older(self, a, b) -> Optional[bool]:
        """Is a born before b? None if either birthday is unknown."""
        ba, bb = self.person(a).get('born'), self.person(b).get('born')
        if not ba or not bb or ba == bb:
            return None
        return ba < bb

    def neighbors(self, x) -> List[Tuple[str, str]]:
        """(y, kind): U = y is x's parent, D = y is x's child, E = spouse."""
        return ([(p, 'U') for p in self.parents(x)] + [(c, 'D') for c in self.children(x)]
                + [(s, 'E') for s in self.spouses(x)])

    # ---- one step -----------------------------------------------------------
    def _letter(self, rel, pid):
        return LETTER_FOR[(rel, self.sex(pid))]

    def _sibling_token(self, x, y, mod_hint='') -> str:
        px, py = self.parents(x), self.parents(y)
        if mod_hint == 's':
            mod = 's'
        else:
            mod = 'h' if (px & py) and px != py else ''
        elder = self.older(y, x)
        age = '' if elder is None else ('+' if elder else '-')
        return mod + self._letter('sibling', y) + age

    def step_from(self, x: str, step: Step, last: bool = True) -> List[Tuple[str, str]]:
        """
        People one step from x, each with the realized token (sex, age and half filled in).
        A spouse step that ends the path means the current spouse; partway through a path
        (wife's brother, ...) earlier marriages count too.
        """
        out = []
        ok_sex = lambda pid: step.sex is None or self.sex(pid) == step.sex
        if step.rel == 'parent':
            pars = self.parents(x)
            if step.mod == 's':
                self.load(pars)
                cands = {s for p in pars for s in self.spouses(p)} - pars - {x}
                out = [(s, 's' + self._letter('parent', s)) for s in cands if ok_sex(s)]
            else:
                out = [(p, self._letter('parent', p)) for p in pars if ok_sex(p)]
        elif step.rel == 'child':
            kids = self.children(x)
            if step.mod == 's':
                sps = self.spouses(x)
                self.load(sps)
                cands = {c for s in sps for c in self.children(s)} - kids - {x}
                out = [(c, 's' + self._letter('child', c)) for c in cands if ok_sex(c)]
            else:
                out = [(c, self._letter('child', c)) for c in kids if ok_sex(c)]
        elif step.rel == 'spouse':
            sps = self.spouses(x)
            current = [s for s, st in sps.items() if st != 'previous']
            pick = (current or list(sps)) if last else list(sps)
            out = [(s, self._letter('spouse', s)) for s in pick if ok_sex(s)]
        else:  # sibling
            pars = self.parents(x)
            self.load(pars)
            if step.mod == 's':
                self.load({s for p in pars for s in self.spouses(p)})
                step_pars = {s for p in pars for s in self.spouses(p)} - pars
                self.load(step_pars)
                cands = {c for sp in step_pars for c in self.children(sp)}
                self.load(cands)
                cands = {c for c in cands if c != x and not (self.parents(c) & pars)}
                out = [(c, self._sibling_token(x, c, 's')) for c in cands if ok_sex(c)]
            else:
                cands = {c for p in pars for c in self.children(p)} - {x}
                self.load(cands)
                for c in cands:
                    if not ok_sex(c):
                        continue
                    tok = self._sibling_token(x, c)
                    half = tok.startswith('h')
                    if step.mod == 'h' and not half:
                        continue
                    if step.age:
                        elder = self.older(c, x)
                        if elder is not None and elder != (step.age == '+'):
                            continue  # known to be the wrong side; unknown birthdays stay in
                    out.append((c, tok))
        return sorted(out, key=lambda t: (self.person(t[0]).get('born') or '9999', t[0]))

    # ---- whole paths -------------------------------------------------------------
    def resolve(self, anchor: str, steps: List[Step], hints: Optional[Dict[int, str]] = None) -> List[dict]:
        """
        Everyone at the end of the path from anchor. Each result: {'id', 'tokens'} where tokens
        is the relation as it really is (e.g. a query for 'PF' gives 'FF' or 'MF').
        hints: {step index: name} narrows a step to people with that name.
        """
        frontier = [(anchor, [], {anchor})]
        for i, step in enumerate(steps):
            nxt, seen = [], set()
            self.load(p for p, _, _ in frontier)
            for x, toks, visited in frontier:
                for y, tok in self.step_from(x, step, last=i == len(steps) - 1):
                    if y in visited or y in seen:
                        continue
                    if hints and hints.get(i) and name_score(self.person(y), hints[i]) < 0.8:
                        continue
                    seen.add(y)
                    nxt.append((y, toks + [tok], visited | {y}))
            frontier = nxt
            if not frontier:
                break
        return [{'id': y, 'tokens': toks} for y, toks, _ in frontier]

    def resolve_any(self, anchor: str, codes: List[str], hints=None) -> List[dict]:
        """Union over alternative codes ('uncle' = PB or PZH), first reading first."""
        out, seen = [], set()
        for code in codes:
            for r in self.resolve(anchor, parse_code(code), hints):
                if r['id'] not in seen:
                    seen.add(r['id'])
                    out.append(r)
        return out

    def relate(self, a: str, b: str, max_depth: int = MAX_DEPTH) -> Optional[List[str]]:
        """Tokens of b as seen from a, through the shortest and most natural connection."""
        if a == b:
            return []
        dist = {'a': {a: 0}, 'b': {b: 0}}
        pred = {'a': {a: []}, 'b': {b: []}}
        front = {'a': [a], 'b': [b]}
        depth = {'a': 0, 'b': 0}
        meet = set()
        while front['a'] and front['b'] and depth['a'] + depth['b'] < max_depth:
            side = 'a' if len(front['a']) <= len(front['b']) else 'b'
            self.load(front[side])
            nxt = []
            for x in front[side]:
                for y, kind in self.neighbors(x):
                    d = depth[side] + 1
                    if y not in dist[side]:
                        dist[side][y] = d
                        pred[side][y] = [(x, kind)]
                        nxt.append(y)
                    elif dist[side][y] == d:
                        pred[side][y].append((x, kind))
            front[side], depth[side] = nxt, depth[side] + 1
            meet = set(dist['a']) & set(dist['b'])
            if meet:
                break
        if not meet:
            return None
        best = min(dist['a'][m] + dist['b'][m] for m in meet)
        meet = [m for m in meet if dist['a'][m] + dist['b'][m] == best]

        inverse = {'U': 'D', 'D': 'U', 'E': 'E'}

        def chains(side, node, limit=60):
            """Hop lists between the side's start and node: [(from, to, kind)] walking away from start."""
            if not pred[side][node]:
                return [[]]
            out = []
            for prev, kind in pred[side][node]:
                for c in chains(side, prev, limit):
                    out.append(c + [(prev, node, kind)])
                    if len(out) >= limit:
                        return out
            return out

        candidates = []
        for m in meet:
            for left in chains('a', m):
                for right in chains('b', m):
                    # right walks b -> m; turn it into m -> b
                    back = [(to, frm, inverse[kind]) for frm, to, kind in reversed(right)]
                    candidates.append(left + back)
                    if len(candidates) > 400:
                        break
        scored = [(self._score(toks), toks) for toks in (self._hops_to_tokens(h) for h in candidates)]
        scored.sort(key=lambda t: (t[0], ''.join(t[1])))  # ties broken the same way every run
        return scored[0][1]

    def _hops_to_tokens(self, hops) -> List[str]:
        out, i = [], 0
        while i < len(hops):
            x, y, kind = hops[i]
            if kind == 'U' and i + 1 < len(hops) and hops[i + 1][2] == 'D' and hops[i + 1][1] != x:
                z = hops[i + 1][1]
                out.append(self._sibling_token(x, z))
                i += 2
                continue
            rel = {'U': 'parent', 'D': 'child', 'E': 'spouse'}[kind]
            out.append(self._letter(rel, y))
            i += 1
        return out

    @staticmethod
    def _score(tokens: List[str]) -> tuple:
        letters = [t.lstrip('hs')[0] for t in tokens]
        spouse = sum(1 for l in letters if l in 'HWE')
        coparent = sum(1 for a, b in zip(letters, letters[1:]) if a in 'SDC' and b in 'FMP')
        half = sum(1 for t in tokens if t.startswith('h'))
        return (coparent, spouse, len(tokens), half)

    # ---- finding people by name -------------------------------------------------
    def family_around(self, anchor: str, radius: int = 8, limit: int = 5000) -> Dict[str, int]:
        """Everyone within `radius` links of anchor, with their distance."""
        dist, front = {anchor: 0}, [anchor]
        for d in range(1, radius + 1):
            self.load(front)
            nxt = []
            for x in front:
                for y, _ in self.neighbors(x):
                    if y not in dist:
                        dist[y] = d
                        nxt.append(y)
            front = nxt
            if not front or len(dist) > limit:
                break
        return dist

    def find_by_name(self, anchor: str, name: str, radius: int = 8) -> List[dict]:
        """People in anchor's family whose name matches, closest first."""
        dist = self.family_around(anchor, radius)
        scored = []
        for pid, d in dist.items():
            s = name_score(self.person(pid), name)
            if s >= 0.8:
                scored.append((-round(s, 2), d, pid))
        scored.sort()
        if scored and scored[0][0] <= -0.99:  # exact matches win over fuzzy ones
            scored = [t for t in scored if t[0] <= -0.99]
        return [{'id': pid, 'distance': d, 'score': -s} for s, d, pid in scored]


# ---- naming ------------------------------------------------------------------
def _split(token: str):
    m = TOKEN_RE.fullmatch(token)
    return m.groups() if m else ('', token, '')


def _ordinal(n: int) -> str:
    words = {1: 'first', 2: 'second', 3: 'third', 4: 'fourth', 5: 'fifth', 6: 'sixth', 7: 'seventh', 8: 'eighth'}
    return words.get(n, f'{n}th')


def _times(n: int) -> str:
    return {1: 'once', 2: 'twice', 3: 'three times'}.get(n, f'{n} times')


def _greats(n: int) -> str:
    return 'great-' * n if n <= 3 else f'{n}x great-'


def _by_sex(sex, male, female, neutral):
    return male if sex == 'M' else female if sex == 'F' else neutral


def describe_en(tokens: List[str]) -> str:
    words = []
    for t in tokens:
        mod, letter, age = _split(t)
        w = kin_terms.STEP_WORDS['en'][letter]
        if age:
            w = ('elder ' if age == '+' else 'younger ') + w
        if mod == 'h':
            w = 'half-' + w
        elif mod == 's':
            w = 'step' + w
        words.append(w)
    return "'s ".join(words)


def _blood_en(u: int, d: int, sex, first_letter, half: bool, age: str) -> str:
    side = {'F': 'paternal ', 'M': 'maternal '}.get(first_letter, '') if u >= 2 else ''
    if d == 0:
        base = _by_sex(sex, 'father', 'mother', 'parent')
        if u == 1:
            return base
        return side + _greats(u - 2) + 'grand' + base
    if u == 0:
        base = _by_sex(sex, 'son', 'daughter', 'child')
        if d == 1:
            return base
        return _greats(d - 2) + 'grand' + base
    if u == 1 and d == 1:
        w = _by_sex(sex, 'brother', 'sister', 'sibling')
        if half:
            w = 'half-' + w
        if age:
            w = ('elder ' if age == '+' else 'younger ') + w
        return w
    if u == 1:
        base = _by_sex(sex, 'nephew', 'niece', 'niece/nephew')
        return base if d == 2 else (_greats(d - 3) + 'grand' + base)
    if d == 1:
        base = _by_sex(sex, 'uncle', 'aunt', 'uncle/aunt')
        return side + (base if u == 2 else _greats(u - 2) + base)
    degree, removed = min(u, d) - 1, abs(u - d)
    w = f'{_ordinal(degree)} cousin'
    if removed:
        w += f' {_times(removed)} removed'
    return side + w


def name_en(tokens: List[str]) -> str:
    if not tokens:
        return 'yourself'
    parts = [_split(t) for t in tokens]
    if len(tokens) == 1:
        mod, letter, age = parts[0]
        rel, sex = LETTERS[letter]
        if mod == 's':
            return 'step' + kin_terms.STEP_WORDS['en'][letter]
        if rel == 'spouse':
            return kin_terms.STEP_WORDS['en'][letter]
        if rel == 'sibling':
            return _blood_en(1, 1, sex, None, mod == 'h', age)
        return kin_terms.STEP_WORDS['en'][letter]
    if any(p[0] == 's' for p in parts):
        return describe_en(tokens)

    prefix = parts[0] if LETTERS[parts[0][1]][0] == 'spouse' else None
    suffix = parts[-1] if LETTERS[parts[-1][1]][0] == 'spouse' else None
    core = parts[(1 if prefix else 0):(len(parts) - 1 if suffix else len(parts))]
    # the shape must be: up* [sibling] down*
    u = d = 0
    phase = 'up'
    half, age = False, ''
    for mod, letter, a in core:
        rel = LETTERS[letter][0]
        if rel == 'parent' and phase == 'up':
            u += 1
        elif rel == 'sibling' and phase == 'up':
            u += 1
            d += 1
            half, age = mod == 'h', a
            phase = 'down'
        elif rel == 'child':
            d += 1
            phase = 'down'
        else:
            return describe_en(tokens)
    target_sex = LETTERS[parts[-1][1]][1]
    blood_sex = LETTERS[core[-1][1]][1] if core else None
    first_letter = core[0][1] if core else None
    blood = _blood_en(u, d, blood_sex, first_letter, half, age if len(core) == 1 else '') if core else ''

    if prefix and not suffix:
        spouse_word = kin_terms.STEP_WORDS['en'][prefix[1]]
        if (u, d) == (1, 0):
            return _by_sex(target_sex, 'father-in-law', 'mother-in-law', 'parent-in-law')
        if (u, d) == (0, 1):
            return _by_sex(target_sex, 'stepson', 'stepdaughter', 'stepchild')
        if (u, d) == (1, 1):
            return _by_sex(target_sex, 'brother-in-law', 'sister-in-law', 'sibling-in-law')
        if (u, d) == (2, 0):
            return _by_sex(target_sex, 'grandfather-in-law', 'grandmother-in-law', 'grandparent-in-law')
        return f"{spouse_word}'s {blood}"
    if suffix and not prefix:
        if not core:
            return kin_terms.STEP_WORDS['en'][suffix[1]]
        if (u, d) == (1, 0):
            return _by_sex(target_sex, 'stepfather', 'stepmother', 'stepparent')
        if (u, d) == (0, 1):
            return _by_sex(target_sex, 'son-in-law', 'daughter-in-law', 'child-in-law')
        if (u, d) == (1, 1):
            return _by_sex(target_sex, 'brother-in-law', 'sister-in-law', 'sibling-in-law')
        if (u, d) == (0, 2):
            return _by_sex(target_sex, 'grandson-in-law', 'granddaughter-in-law', 'grandchild-in-law')
        if d == 1 and u >= 2:
            return _blood_en(u, 1, target_sex, first_letter, False, '') + ' (by marriage)'
        if u == 1 and d == 2:
            return _by_sex(target_sex, 'nephew-in-law', 'niece-in-law', 'niece/nephew-in-law')
        return f"{blood}'s {kin_terms.STEP_WORDS['en'][suffix[1]]}"
    if prefix and suffix and (u, d) == (1, 1):
        return _by_sex(target_sex, 'brother-in-law', 'sister-in-law', 'sibling-in-law')
    if prefix or suffix:
        return describe_en(tokens)
    return blood


def _variants(tokens: List[str]) -> List[str]:
    """Lookup keys, most specific first: exact, then without elder/younger, then without half."""
    no_age = [t.rstrip('+-') for t in tokens]
    no_half = [t[1:] if t.startswith('h') else t for t in tokens]
    plain = [t[1:] if t.startswith('h') else t for t in no_age]
    out = []
    for v in (tokens, no_age, no_half, plain):
        k = ''.join(v)
        if k not in out:
            out.append(k)
    return out


def _lookup(tokens: List[str], lang: str) -> Optional[str]:
    table = kin_terms.TERMS.get(lang) or {}
    for key in _variants(tokens):
        if key in table:
            return table[key][0]
    return None


def _token_sex(token: str) -> Optional[str]:
    return LETTERS[_split(token)[1]][1]


def _step_word(token: str, lang: str) -> str:
    mod, letter, age = _split(token)
    found = _lookup([token], lang)
    if found:
        return found
    return kin_terms.STEP_WORDS.get(lang, kin_terms.STEP_WORDS['en'])[letter]


def name(tokens: List[str], lang: str = 'en') -> str:
    """The word for this relation in a language; a description where there is no single word."""
    if not tokens:
        return {'en': 'you', 'hi': 'आप', 'hi-Latn': 'aap'}.get(lang, 'you')
    if lang == 'en' or lang not in kin_terms.TERMS:
        return name_en(tokens)
    found = _lookup(tokens, lang)
    if found:
        return found
    # Longest known pieces, joined: दादा + भाई -> "दादा के भाई"
    pieces, i = [], 0
    while i < len(tokens):
        for j in range(len(tokens), i, -1):
            term = _lookup(tokens[i:j], lang)
            if term:
                pieces.append((term, _token_sex(tokens[j - 1])))
                i = j
                break
        else:
            pieces.append((_step_word(tokens[i], lang), _token_sex(tokens[i])))
            i += 1
    if lang in ('hi', 'hi-Latn'):
        ka, ki, ke = ('का', 'की', 'के') if lang == 'hi' else ('ka', 'ki', 'ke')
        out = pieces[0][0]
        for k in range(1, len(pieces)):
            word, sex = pieces[k]
            first = word.split(' ')[0]
            honorific = first.endswith('े') or (lang == 'hi-Latn' and first.endswith('e') and ' ' in word)
            joint = ki if sex == 'F' else (ka if k == len(pieces) - 1 and not honorific else ke)
            out += f' {joint} {word}'
        return out
    return ' → '.join(p[0] for p in pieces)


def detail_en(tokens: List[str]) -> Optional[str]:
    """'father's elder brother' when the plain term (e.g. 'uncle') hides which one."""
    if len(tokens) < 2:
        return None
    letters = [_split(t)[1] for t in tokens]
    if all(LETTERS[l][0] == 'parent' for l in letters) or all(LETTERS[l][0] == 'child' for l in letters):
        return None
    return describe_en(tokens)


def code_sex(code: str) -> Optional[str]:
    return parse_code(code)[-1].sex
