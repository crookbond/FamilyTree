"""
One-time migration: move family links from Person properties to Neo4j edges.

Before: each Person stored parent1, parent2, children (list of ids) and
        spouse (list of JSON strings '{"id": ..., "status": ...}' or plain ids).
After:  (parent:Person)-[:PARENT_OF {id, slot}]->(child:Person)   slot = 1 or 2
        (a:Person)-[:SPOUSE_OF {id, status}]-(b:Person)           one edge per couple

parent1/parent2 are the source of truth for PARENT_OF. A `children` entry that
the child does not mirror is added in a free slot when one exists.
Legacy PARENT / SPOUSE / SIBLING edges (from the old /api/relationships route)
are converted too.

Usage (from backend/):
  venv\\Scripts\\python.exe tools\\migrate_to_edges.py            # dry run
  venv\\Scripts\\python.exe tools\\migrate_to_edges.py --apply
"""
import toolenv  # noqa: F401,E402  picks prod (default) or --test database
import argparse
import json
import os

from dotenv import load_dotenv
from neo4j import GraphDatabase


def parse_spouse(entry):
    if isinstance(entry, dict):
        return entry.get('id'), entry.get('status') or 'current'
    if isinstance(entry, str) and entry.strip().startswith('{'):
        d = json.loads(entry)
        return d.get('id'), d.get('status') or 'current'
    return entry, 'current'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(os.path.join(here, '..', '.env'))
    drv = GraphDatabase.driver(toolenv.NEO4J_URI, auth=(toolenv.NEO4J_USER, toolenv.NEO4J_PASSWORD))
    db = toolenv.DATABASE

    with drv.session(database=db) as s:
        people = {r['id']: dict(r) for r in s.run(
            "MATCH (p:Person) RETURN p.id AS id, p.parent1 AS parent1, p.parent2 AS parent2, "
            "coalesce(p.children, []) AS children, coalesce(p.spouse, []) AS spouse, p.gender AS gender")}
        legacy = [dict(r) for r in s.run(
            "MATCH (a:Person)-[r]->(b:Person) WHERE type(r) IN ['PARENT','CHILD','SPOUSE','SIBLING'] "
            "RETURN type(r) AS t, a.id AS a, b.id AS b")]

    parent_edges = {}          # (parent, child) -> slot
    slots = {}                 # child -> {slot: parent}
    problems = []

    def add_parent(parent, child, slot=None):
        if parent not in people or child not in people or parent == child:
            problems.append(f'skip parent link {parent} -> {child}: missing person or self-link')
            return
        if (parent, child) in parent_edges:
            return
        taken = slots.setdefault(child, {})
        if slot is None or slot in taken:
            pref = [2, 1] if (people[parent].get('gender') or '').lower() in ('female', 'f') else [1, 2]
            slot = next((x for x in pref if x not in taken), None)
        if slot is None:
            problems.append(f'skip parent link {parent} -> {child}: child already has two parents')
            return
        taken[slot] = parent
        parent_edges[(parent, child)] = slot

    for cid, p in people.items():
        if p['parent1']:
            add_parent(p['parent1'], cid, 1)
        if p['parent2']:
            add_parent(p['parent2'], cid, 2)
    for pid, p in people.items():
        for c in p['children']:
            add_parent(pid, c)

    spouse_edges = {}          # frozenset -> status
    for pid, p in people.items():
        for entry in p['spouse']:
            sid, status = parse_spouse(entry)
            if sid not in people or sid == pid:
                problems.append(f'skip spouse link {pid} <-> {sid}: missing person or self-link')
                continue
            key = frozenset((pid, sid))
            # 'current' wins if the two sides disagree
            if spouse_edges.get(key) != 'current':
                spouse_edges[key] = status

    for e in legacy:
        if e['t'] == 'PARENT':
            add_parent(e['a'], e['b'])
        elif e['t'] == 'CHILD':
            add_parent(e['b'], e['a'])
        elif e['t'] == 'SPOUSE':
            spouse_edges.setdefault(frozenset((e['a'], e['b'])), 'current')
        elif e['t'] == 'SIBLING':
            for par, slot in list(slots.get(e['a'], {}).items()):
                add_parent(par, e['b'], None)

    print(f'people: {len(people)}')
    print(f'PARENT_OF edges to create: {len(parent_edges)}')
    print(f'SPOUSE_OF edges to create: {len(spouse_edges)}')
    print(f'legacy edges converted and removed: {len(legacy)}')
    print(f'problems: {len(problems)}')
    for p in problems[:20]:
        print('  ', p)
    if not a.apply:
        print('Dry run: nothing written. Re-run with --apply.')
        drv.close()
        return

    p_rows = [{'p': k[0], 'c': k[1], 'slot': v} for k, v in parent_edges.items()]
    s_rows = [{'a': sorted(k)[0], 'b': sorted(k)[1], 'status': v} for k, v in spouse_edges.items()]

    def tx(t):
        t.run("""UNWIND $rows AS row
                 MATCH (p:Person {id: row.p}), (c:Person {id: row.c})
                 MERGE (p)-[r:PARENT_OF]->(c)
                 ON CREATE SET r.id = randomUUID()
                 SET r.slot = row.slot""", rows=p_rows).consume()
        t.run("""UNWIND $rows AS row
                 MATCH (a:Person {id: row.a}), (b:Person {id: row.b})
                 MERGE (a)-[r:SPOUSE_OF]-(b)
                 ON CREATE SET r.id = randomUUID()
                 SET r.status = row.status""", rows=s_rows).consume()
        t.run("MATCH (:Person)-[r]->(:Person) WHERE type(r) IN ['PARENT','CHILD','SPOUSE','SIBLING'] "
              "DELETE r").consume()
        t.run("MATCH (p:Person) REMOVE p.parent1, p.parent2, p.children, p.spouse").consume()

    with drv.session(database=db) as s:
        s.execute_write(tx)
        print('applied:', dict(s.run("""
            RETURN COUNT { ()-[:PARENT_OF]->() } AS parentOf,
                   COUNT { ()-[:SPOUSE_OF]->() } AS spouseOf,
                   COUNT { (p:Person) WHERE p.parent1 IS NOT NULL OR p.children IS NOT NULL
                           OR p.spouse IS NOT NULL } AS leftoverProps""").single()))
    drv.close()


if __name__ == '__main__':
    main()
