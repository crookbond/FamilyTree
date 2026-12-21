"""
Answer key for kinship tests: works out relations from the seed's own record of who is whose
parent and spouse (tests/seed_data/kinship_seed.json), with plain Python sets. It shares no
code with services/kinship.py, so when both agree the engine is right.
"""
import json
import os
import re
import subprocess
import sys
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(HERE, 'seed_data', 'kinship_seed.json')
TOKEN = re.compile(r'([hs]?)([FMPSDCHWEBZG])([+-]?)')
KIND = {'F': ('par', 'M'), 'M': ('par', 'F'), 'P': ('par', None), 'S': ('chi', 'M'), 'D': ('chi', 'F'),
        'C': ('chi', None), 'H': ('spo', 'M'), 'W': ('spo', 'F'), 'E': ('spo', None),
        'B': ('sib', 'M'), 'Z': ('sib', 'F'), 'G': ('sib', None)}


def ensure_seed(database: str, reseed=False):
    """Run the seed if there is no answer key for this database yet."""
    if reseed or not os.path.exists(MANIFEST) or json.load(open(MANIFEST, encoding='utf-8'))['database'] != database:
        subprocess.run([sys.executable, os.path.join(HERE, 'fast_seed_1000.py')], check=True)
    return Oracle(json.load(open(MANIFEST, encoding='utf-8')))


class Oracle:
    def __init__(self, data):
        self.data = data
        self.people = data['people']
        self.me = data['me']
        self.user = data['user']
        self.kids = {}
        for p in self.people.values():
            for par in p['parents']:
                self.kids.setdefault(par, set()).add(p['id'])

    def sex(self, x):
        return self.people[x]['sex']

    def born(self, x):
        return self.people[x]['birthday']

    def parents(self, x):
        return set(self.people[x]['parents'])

    def children(self, x):
        return set(self.kids.get(x, set()))

    def all_spouses(self, x):
        return set(self.people[x]['spouses'])

    def spouses(self, x):
        sp = self.people[x]['spouses']
        current = {s for s, st in sp.items() if st != 'previous'}
        return current or set(sp)

    def step(self, x, token, last=True):
        mod, letter, age = TOKEN.fullmatch(token).groups()
        kind, sex = KIND[letter]
        if kind == 'par':
            out = ({s for p in self.parents(x) for s in self.all_spouses(p)} - self.parents(x) - {x}
                   if mod == 's' else self.parents(x))
        elif kind == 'chi':
            out = ({c for s in self.all_spouses(x) for c in self.children(s)} - self.children(x) - {x}
                   if mod == 's' else self.children(x))
        elif kind == 'spo':
            out = self.spouses(x) if last else self.all_spouses(x)
        else:
            mine = self.parents(x)
            if mod == 's':
                step_parents = {s for p in mine for s in self.all_spouses(p)} - mine
                out = {c for sp in step_parents for c in self.children(sp)
                       if c != x and not (self.parents(c) & mine)}
            else:
                out = {c for p in mine for c in self.children(p)} - {x}
                if mod == 'h':
                    out = {c for c in out if self.parents(c) != mine}
                if age:
                    out = {c for c in out if self.born(c) == self.born(x)
                           or (self.born(c) < self.born(x)) == (age == '+')}
        return {y for y in out if sex is None or self.sex(y) == sex}

    def resolve(self, anchor, code, exes=False):
        """Everyone at the end of the code, never revisiting a person on the same path."""
        tokens = [m.group(0) for m in TOKEN.finditer(code)]
        branches = {(anchor, (anchor,))}
        for i, t in enumerate(tokens):
            last = i == len(tokens) - 1 and not exes
            branches = {(y, path + (y,)) for x, path in branches for y in self.step(x, t, last) if y not in path}
        return {x for x, _ in branches}

    def distance(self, a, b, limit=12):
        """Links between a and b, counting parent, child and spouse links."""
        seen, queue = {a: 0}, deque([a])
        while queue:
            x = queue.popleft()
            if x == b:
                return seen[x]
            if seen[x] >= limit:
                continue
            for y in self.parents(x) | self.children(x) | self.all_spouses(x):
                if y not in seen:
                    seen[y] = seen[x] + 1
                    queue.append(y)
        return None

    def within(self, a, radius):
        seen, queue = {a: 0}, deque([a])
        while queue:
            x = queue.popleft()
            if seen[x] >= radius:
                continue
            for y in self.parents(x) | self.children(x) | self.all_spouses(x):
                if y not in seen:
                    seen[y] = seen[x] + 1
                    queue.append(y)
        return seen

    def name(self, x):
        p = self.people[x]
        return f"{p['firstName']} {p['lastName']}"
