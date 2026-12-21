import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
GET /api/persons/<id>/tree: a whole family tree in one request, cached until something changes.

  1. correct: for 25 people, every descendant (all generations) and every ancestor up to the
     chosen depth matches the answer key, with the right generation numbers and parent links
  2. fast: one request per tree; p95 under 1.5 s uncached, cached repeats under 100 ms
  3. cached: a repeat with the ETag gets 304 and no body; after an add it shows the new person
  4. private profiles show as "Private" to others

Needs the test backend (python app.py --test) and the seed (tests/fast_seed_1000.py).
"""
import random
import sys
import time

import requests
from neo4j import GraphDatabase

from kin_oracle import ensure_seed

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

API = testenv.API_URL
failures, passed = [], 0


def check(name, ok, detail=''):
    global passed
    if ok:
        passed += 1
    else:
        failures.append(f'{name}: {detail}')
        print(f'  FAIL {name}\n       {detail}')


def main():
    oracle = ensure_seed(testenv.DATABASE)
    h = testenv.auth_header(oracle.user)
    driver = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD))

    def tree(pid, up, down, extra_headers=None):
        t = time.time()
        r = requests.get(f'{API}/persons/{pid}/tree', params={'up': up, 'down': down},
                         headers={**h, **(extra_headers or {})}, timeout=60)
        return r, (time.time() - t) * 1000

    # 1. correctness against the answer key
    print('1. Trees vs answer key')
    rng = random.Random(3)
    picks = [oracle.me] + rng.sample(sorted(oracle.people), 24)
    cold, warm = [], []
    for pid in picks:
        r, ms = tree(pid, 3, 'all')
        cold.append(ms)
        if r.status_code != 200:
            check(f'tree {oracle.name(pid)}', False, f'HTTP {r.status_code}')
            continue
        d = r.json()
        got = {p['id']: p['generation'] for p in d['people']}
        want_down, frontier, depth = {}, [pid], 0
        while frontier:
            depth += 1
            frontier = [c for x in frontier for c in oracle.children(x) if c not in want_down]
            for c in frontier:
                want_down.setdefault(c, depth)
        want_up, frontier = {}, [pid]
        for depth in range(1, 4):
            frontier = [p for x in frontier for p in oracle.parents(x)]
            for p in frontier:
                want_up.setdefault(p, -depth)
        if d['truncatedBelow']:
            want_down = {k: v for k, v in want_down.items() if v < d['truncatedBelow']}
        missing = [k for k in {**want_down, **want_up} if k not in got]
        wrong_gen = [k for k, g in {**want_down, **want_up}.items() if k in got and got[k] != g]
        check(f'everyone in {oracle.name(pid)}\'s tree', not missing, f'{len(missing)} missing')
        check(f'generations in {oracle.name(pid)}\'s tree', not wrong_gen, f'{len(wrong_gen)} wrong')
        links = {(l['parent'], l['child']) for l in d['parentLinks']}
        want_links = {(p, c) for c in got for p in oracle.parents(c) if p in got}
        check(f'parent links in {oracle.name(pid)}\'s tree', links == want_links,
              f'{len(want_links - links)} missing, {len(links - want_links)} extra')
        _, ms = tree(pid, 3, 'all')
        warm.append(ms)
    cold.sort(), warm.sort()
    p95 = lambda xs: xs[max(0, int(len(xs) * 0.95) - 1)]
    print(f'2. Speed: uncached p50 {cold[len(cold) // 2]:.0f} ms, p95 {p95(cold):.0f} ms; '
          f'cached p50 {warm[len(warm) // 2]:.0f} ms, p95 {p95(warm):.0f} ms')
    check('uncached p95 under 1.5 s', p95(cold) < 1500, f'{p95(cold):.0f} ms')
    check('cached p95 under 100 ms', p95(warm) < 100, f'{p95(warm):.0f} ms')

    # 1b. whole family (wide), 3 generations up: every ancestor's descendants, the branches sideways
    #     (great-grandparents' children = grandparents' siblings, PPG, and their families)
    print('1b. Whole family (uncles, aunts, cousins)')
    for pid in picks[:10]:
        r = requests.get(f'{API}/persons/{pid}/tree', params={'up': 3, 'down': 'all', 'wide': 1},
                         headers=h, timeout=60)
        d = r.json()
        got = {p['id']: p['generation'] for p in d['people']}
        for code, g in (('PG', -1), ('PGC', 0), ('PGCC', 1), ('PPG', -2), ('PPGC', -1), ('PPGCC', 0)):
            want = oracle.resolve(pid, code) - {pid}
            missing = want - set(got)
            wrong = [x for x in want & set(got) if got[x] != g]
            check(f'{code} in {oracle.name(pid)}\'s whole family', not missing and not wrong,
                  f'{len(missing)} missing, {len(wrong)} at the wrong generation')
        has_more = any(oracle.parents(x) for x, g in got.items() if g == -3)
        check(f'moreAbove for {oracle.name(pid)}', d['moreAbove'] == has_more, f"{d['moreAbove']} vs {has_more}")

    # 3. ETag and invalidation
    print('3. Cache')
    r, _ = tree('me', 2, 'all')
    etag = r.headers.get('ETag')
    r304, _ = tree('me', 2, 'all', {'If-None-Match': etag})
    check('unchanged tree answers 304', r304.status_code == 304 and not r304.content, r304.status_code)
    before = len(r.json()['people'])
    requests.post(f'{API}/assistant', json={'message': 'Treetest Kidd is my son'}, headers=h, timeout=60)
    requests.post(f'{API}/assistant', json={'message': 'yes'}, headers=h, timeout=60)
    r2, _ = tree('me', 2, 'all', {'If-None-Match': etag})
    check('after adding a son the tree changes', r2.status_code == 200 and len(r2.json()['people']) == before + 1,
          f'{r2.status_code}')

    # 4. privacy
    print('4. Privacy')
    with driver.session(database=testenv.DATABASE) as s:
        kid = s.run("MATCH (p:Person {firstName:'Treetest'}) SET p.isPrivate = true, p.claimedBy = 'someone-else' "
                    "RETURN p.id AS id").single()
    requests.put(f'{API}/persons/{oracle.me}', json={}, headers=h, timeout=30)  # any write clears the cache
    r3, _ = tree('me', 2, 'all')
    shown = next((p for p in r3.json()['people'] if kid and p['id'] == kid['id']), None)
    check('private relative is masked', shown and shown['firstName'] == 'Private' and not shown['birthday'], shown)

    with driver.session(database=testenv.DATABASE) as s:
        s.run("MATCH (p:Person {firstName:'Treetest'}) DETACH DELETE p").consume()
    r404, _ = tree('no-such-person', 1, 1)
    check('unknown person is 404', r404.status_code == 404, r404.status_code)
    driver.close()
    print(f'\nFamily tree: {passed}/{passed + len(failures)} passed')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
