import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Seed ~1,000 people in realistic families, straight into the test database (no API calls).

    python tests/fast_seed_1000.py                 # ~1,000 people, same families every run
    python tests/fast_seed_1000.py --people 3000   # bigger
    python tests/fast_seed_1000.py --seed 7        # different families

What it builds:
  - 14 founding couples born around 1900, each a clan with its own surname
  - 5-6 generations down to today; big families early, smaller later; children 1-4 years apart, mothers 20+ at first birth,
    so "elder"/"younger" and generations are real
  - most adults marry: someone from another clan (never a sibling or first cousin) or a
    newcomer from outside the tree; a few remarry and have children again (half and step siblings)
  - Indian first names, so Hindi/Marathi/Bengali... kinship words make sense
  - one account ("Kin Seed") claims a young person with a deep family on both sides

Links are written as PARENT_OF / SPOUSE_OF edges, the way the app stores them. Everything is
tagged seedSet = 'kinship'; re-running replaces the previous seed and leaves other data alone.

The answer key goes to tests/seed_data/kinship_seed.json: every person with their parents and
spouses, for tests that check the app's answers against independent code.
"""
import argparse
import json
import os
import random
import sys
import uuid
from datetime import datetime, timezone

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

from neo4j import GraphDatabase

from services.neo4j_service import new_link_props

SEED_SET = 'kinship'
USER_ID = 'kin-seed-user'
MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seed_data', 'kinship_seed.json')

MALE = ['Aarav', 'Vivaan', 'Aditya', 'Arjun', 'Rohan', 'Rahul', 'Amit', 'Sanjay', 'Rajesh', 'Suresh', 'Ramesh',
        'Mahesh', 'Dinesh', 'Ganesh', 'Prakash', 'Vijay', 'Ajay', 'Anil', 'Sunil', 'Manoj', 'Ashok', 'Deepak',
        'Vikram', 'Karan', 'Nikhil', 'Varun', 'Kunal', 'Gaurav', 'Harish', 'Mohan', 'Shyam', 'Ram', 'Krishna',
        'Gopal', 'Hari', 'Mukesh', 'Naresh', 'Pankaj', 'Rakesh', 'Satish', 'Yogesh', 'Om', 'Dev', 'Ishaan',
        'Kabir', 'Reyansh', 'Ayaan', 'Shaurya', 'Atharv', 'Laksh', 'Pranav', 'Siddharth', 'Tushar', 'Umesh']
FEMALE = ['Ananya', 'Diya', 'Priya', 'Pooja', 'Neha', 'Sneha', 'Kavita', 'Sunita', 'Anita', 'Geeta', 'Sita',
          'Radha', 'Lakshmi', 'Savitri', 'Kamla', 'Shanti', 'Usha', 'Asha', 'Rekha', 'Meena', 'Seema', 'Nisha',
          'Ritu', 'Swati', 'Shweta', 'Aarti', 'Divya', 'Jyoti', 'Kiran', 'Lata', 'Madhu', 'Nirmala', 'Pushpa',
          'Saroj', 'Uma', 'Vandana', 'Aditi', 'Isha', 'Kriti', 'Myra', 'Saanvi', 'Anika', 'Kiara', 'Riya',
          'Tara', 'Zoya', 'Bhavna', 'Chitra', 'Durga', 'Gauri', 'Hema', 'Indira', 'Jaya', 'Mala']
CLANS = ['Dube', 'Sharma', 'Verma', 'Mishra', 'Patel', 'Iyer', 'Reddy', 'Banerjee', 'Kulkarni', 'Singh',
         'Desai', 'Nair', 'Joshi', 'Pandey']
OUTSIDERS = ['Gupta', 'Agarwal', 'Chauhan', 'Rao', 'Menon', 'Bose', 'Kapoor', 'Malhotra', 'Saxena',
             'Tiwari', 'Shukla', 'Yadav', 'Bhat', 'Pillai', 'Ghosh', 'Mehta', 'Chopra', 'Trivedi']
THIS_YEAR = 2025


class Family:
    def __init__(self, rng: random.Random, target: int):
        self.rng, self.target = rng, target
        self.people = {}

    def person(self, sex, year, last, parents=()):
        pid = str(uuid.UUID(int=self.rng.getrandbits(128)))
        first = self.rng.choice(MALE if sex == 'M' else FEMALE)
        self.people[pid] = {'id': pid, 'firstName': first, 'lastName': last, 'sex': sex,
                            'birthday': f'{year}-{self.rng.randint(1, 12):02d}-{self.rng.randint(1, 28):02d}',
                            'parents': list(parents), 'spouses': {}}
        return pid

    def year(self, pid):
        return int(self.people[pid]['birthday'][:4])

    def marry(self, a, b, status='current'):
        self.people[a]['spouses'][b] = status
        self.people[b]['spouses'][a] = status

    def grandparents(self, pid):
        return {g for p in self.people[pid]['parents'] for g in self.people[p]['parents']}

    def related_closely(self, a, b):
        pa, pb = set(self.people[a]['parents']), set(self.people[b]['parents'])
        return bool(pa & pb) or bool(self.grandparents(a) & self.grandparents(b))

    def build(self):
        rng = self.rng
        couples = []
        for clan in CLANS:
            h = self.person('M', rng.randint(1893, 1905), clan)
            w = self.person('F', self.year(h) + rng.randint(1, 7), rng.choice(OUTSIDERS))
            self.marry(h, w)
            couples.append((h, w))
        while couples and len(self.people) < self.target:
            kids = []
            for h, w in couples:
                kids += self.have_children(h, w)
                if len(self.people) >= self.target:
                    break
                # a few men remarry after the first marriage and have more children
                if rng.random() < 0.08 and len(self.people) < self.target:
                    self.people[h]['spouses'][w] = self.people[w]['spouses'][h] = 'previous'
                    w2 = self.person('F', self.year(h) + rng.randint(3, 12), rng.choice(OUTSIDERS))
                    self.marry(h, w2)
                    kids += self.have_children(h, w2, start=max(self.year(w2) + 21, self.year(h) + 30))
            couples = self.pair_up(kids)

    def have_children(self, father, mother, start=None):
        rng = self.rng
        year = start or self.year(mother) + rng.randint(20, 27)
        out = []
        era = self.year(mother)
        sizes = [2, 3, 4, 4, 5, 5, 6, 7] if era < 1945 else [2, 2, 3, 3, 4, 4, 5] if era < 1975 else [1, 2, 2, 2, 3, 3]
        for _ in range(rng.choice(sizes)):
            if year > THIS_YEAR - 1 or len(self.people) >= self.target:
                break
            last = self.people[father]['lastName']
            out.append(self.person(rng.choice('MF'), year, last, [father, mother]))
            year += rng.randint(1, 4)
        return out

    def pair_up(self, kids):
        rng = self.rng
        adults = [k for k in kids if THIS_YEAR - self.year(k) >= 22]
        rng.shuffle(adults)
        taken, couples = set(), []
        for k in adults:
            if k in taken or rng.random() > 0.85:
                continue
            sex = self.people[k]['sex']
            match = next((o for o in adults if o not in taken and o != k and self.people[o]['sex'] != sex
                          and self.people[o]['lastName'] != self.people[k]['lastName']
                          and abs(self.year(o) - self.year(k)) <= 7 and not self.related_closely(o, k)
                          and rng.random() < 0.5), None)
            if match is None:
                yr = self.year(k) + (rng.randint(-2, 6) if sex == 'M' else rng.randint(-6, 2))
                match = self.person('F' if sex == 'M' else 'M', yr, rng.choice(OUTSIDERS))
            taken |= {k, match}
            h, w = (k, match) if sex == 'M' else (match, k)
            self.marry(h, w)
            if THIS_YEAR - self.year(w) >= 21:
                couples.append((h, w))
        return couples

    def best_me(self):
        """A young person with both sides of the family deep and wide: good for testing."""
        def score(pid):
            p = self.people[pid]
            if len(p['parents']) != 2 or THIS_YEAR - self.year(pid) < 18:
                return -1
            father = next(x for x in p['parents'] if self.people[x]['sex'] == 'M')
            mother = next(x for x in p['parents'] if self.people[x]['sex'] == 'F')
            s = 0
            for par in (father, mother):
                gps = self.people[par]['parents']
                s += 3 * len(gps) + sum(2 * len(self.people[g]['parents']) for g in gps)
                sibs = {c for g in gps for c in self.children(g)} - {par}
                s += len(sibs)
            s += 2 * bool(p['spouses'])
            return s
        self._kids = None
        return max(self.people, key=score)

    def children(self, pid):
        if getattr(self, '_kids', None) is None:
            self._kids = {}
            for q in self.people.values():
                for par in q['parents']:
                    self._kids.setdefault(par, []).append(q['id'])
        return self._kids.get(pid, [])


def write(fam: Family, me: str, driver):
    now = datetime.now(timezone.utc).isoformat()
    people = [{'id': p['id'], 'firstName': p['firstName'], 'lastName': p['lastName'],
               'gender': 'Male' if p['sex'] == 'M' else 'Female', 'birthday': p['birthday'], 'location': '',
               'isPrivate': False, 'misc': '{}', 'seedSet': SEED_SET, 'createdAt': now, 'createdBy': USER_ID}
              for p in fam.people.values()]
    parent_links, spouse_links, seen = [], [], set()
    for p in fam.people.values():
        for par in p['parents']:
            slot = 1 if fam.people[par]['sex'] == 'M' else 2
            parent_links.append({'parent': par, 'child': p['id'],
                                 'props': {**new_link_props(None, source='seed'), 'slot': slot}})
        for sp, status in p['spouses'].items():
            key = tuple(sorted((p['id'], sp)))
            if key not in seen:
                seen.add(key)
                spouse_links.append({'a': key[0], 'b': key[1],
                                     'props': {**new_link_props(None, source='seed'), 'status': status}})
    with driver.session(database=testenv.DATABASE) as s:
        removed = s.run("MATCH (p:Person {seedSet: $set}) DETACH DELETE p RETURN count(*) AS n", set=SEED_SET).single()['n']
        s.run("MATCH (u:User {id: $u}) DETACH DELETE u", u=USER_ID).consume()
        print(f'  removed the previous kinship seed ({removed} people)')
        for i in range(0, len(people), 500):
            s.run("UNWIND $rows AS r CREATE (p:Person) SET p = r", rows=people[i:i + 500]).consume()
        for i in range(0, len(parent_links), 500):
            s.run("""UNWIND $rows AS r MATCH (a:Person {id: r.parent}), (b:Person {id: r.child})
                     CREATE (a)-[x:PARENT_OF]->(b) SET x = r.props""", rows=parent_links[i:i + 500]).consume()
        for i in range(0, len(spouse_links), 500):
            s.run("""UNWIND $rows AS r MATCH (a:Person {id: r.a}), (b:Person {id: r.b})
                     CREATE (a)-[x:SPOUSE_OF]->(b) SET x = r.props""", rows=spouse_links[i:i + 500]).consume()
        mp = fam.people[me]
        s.run("""CREATE (u:User {id: $u, email: 'kin.seed@example.test', firstName: $f, lastName: $l,
                                 birthday: $b, emailVerified: true, createdAt: $now})""",
              u=USER_ID, f=mp['firstName'], l=mp['lastName'], b=mp['birthday'], now=now).consume()
        s.run("MATCH (p:Person {id: $id}) SET p.claimedBy = $u", id=me, u=USER_ID).consume()
    return len(parent_links), len(spouse_links)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--people', type=int, default=1000)
    ap.add_argument('--seed', type=int, default=42)
    args = ap.parse_args()

    fam = Family(random.Random(args.seed), args.people)
    fam.build()
    me = fam.best_me()
    driver = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD))
    try:
        n_parent, n_spouse = write(fam, me, driver)
    finally:
        driver.close()

    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    with open(MANIFEST, 'w', encoding='utf-8') as f:
        json.dump({'created': datetime.now(timezone.utc).isoformat(), 'database': testenv.DATABASE,
                   'seed': args.seed, 'user': USER_ID, 'me': me, 'people': fam.people}, f)
    gens = {}
    for p in fam.people.values():
        gens[p['birthday'][:3] + '0s'] = gens.get(p['birthday'][:3] + '0s', 0) + 1
    mp = fam.people[me]
    print(f'Seeded {len(fam.people)} people, {n_parent} parent links, {n_spouse} marriages '
          f'into {testenv.DATABASE}')
    print('  born by decade: ' + ', '.join(f'{k} {v}' for k, v in sorted(gens.items())))
    print(f"  account {USER_ID} claims {mp['firstName']} {mp['lastName']} (born {mp['birthday']})")
    print(f'  answer key: {MANIFEST}')


if __name__ == '__main__':
    main()
