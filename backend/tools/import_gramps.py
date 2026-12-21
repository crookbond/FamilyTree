"""
Import a Gramps package (.gpkg) or Gramps XML (.gramps) file into the
FamilyTree Neo4j database as Person nodes.

Mapping:
  - surname: Gramps <surname> text, or its "prefix" attribute when the text is empty
  - father -> child is a PARENT_OF edge with slot 1, mother -> child slot 2
  - each Gramps couple becomes one SPOUSE_OF edge (status "current")
  - birth date and place -> birthday / birthDate / location
  - misc keeps the Gramps ID, nickname and an importBatch tag for rollback

Usage (from backend/):
  venv\\Scripts\\python.exe tools\\import_gramps.py FILE [--dry-run]
  venv\\Scripts\\python.exe tools\\import_gramps.py --rollback BATCH
"""
import toolenv  # noqa: F401,E402  picks prod (default) or --test database
import argparse
import gzip
import io
import json
import os
import sys
import tarfile
import uuid
import xml.etree.ElementTree as ET

from dotenv import load_dotenv
from neo4j import GraphDatabase

NS = {'g': 'http://gramps-project.org/xml/1.7.1/'}


def read_gramps_xml(path):
    raw = open(path, 'rb').read()
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    # .gpkg is a tar holding data.gramps (itself gzipped XML)
    if raw[257:262] == b'ustar':
        with tarfile.open(fileobj=io.BytesIO(raw)) as t:
            member = next(m for m in t.getmembers() if m.name.endswith('.gramps'))
            raw = t.extractfile(member).read()
        if raw[:2] == b'\x1f\x8b':
            raw = gzip.decompress(raw)
    root = ET.fromstring(raw)
    ns_uri = root.tag[1:].split('}')[0] if root.tag.startswith('{') else ''
    return root, {'g': ns_uri}


def parse(root, ns):
    places = {}
    for p in root.iterfind('.//g:placeobj', ns):
        pn = p.find('g:pname', ns)
        places[p.get('handle')] = (pn.get('value') or pn.text or '') if pn is not None else ''

    events = {}
    for e in root.iterfind('.//g:event', ns):
        d = e.find('g:dateval', ns)
        pl = e.find('g:place', ns)
        events[e.get('handle')] = {
            'type': e.findtext('g:type', default='', namespaces=ns),
            'date': d.get('val') if d is not None else '',
            'place': places.get(pl.get('hlink'), '') if pl is not None else '',
        }

    people = {}
    for p in root.iterfind('.//g:person', ns):
        n = p.find('g:name', ns)
        first, last, nick = '', '', ''
        if n is not None:
            first = (n.findtext('g:first', default='', namespaces=ns) or '').strip()
            nick = (n.findtext('g:nick', default='', namespaces=ns) or '').strip()
            sn = n.find('g:surname', ns)
            if sn is not None:
                last = ((sn.text or '').strip() or (sn.get('prefix') or '').strip())
        g = p.findtext('g:gender', default='', namespaces=ns)
        birth, death = {}, {}
        for er in p.iterfind('g:eventref', ns):
            ev = events.get(er.get('hlink'))
            if ev and ev['type'] == 'Birth':
                birth = ev
            elif ev and ev['type'] == 'Death':
                death = ev
        people[p.get('handle')] = {
            'grampsId': p.get('id'), 'first': first, 'last': last, 'nick': nick,
            'gender': {'M': 'Male', 'F': 'Female'}.get(g),
            'birth': birth, 'death': death,
            'parent1': None, 'parent2': None, 'children': [], 'spouses': [],
        }

    for f in root.iterfind('.//g:family', ns):
        fa = f.find('g:father', ns)
        mo = f.find('g:mother', ns)
        fh = fa.get('hlink') if fa is not None else None
        mh = mo.get('hlink') if mo is not None else None
        kids = [c.get('hlink') for c in f.iterfind('g:childref', ns)]
        if fh and mh:
            people[fh]['spouses'].append(mh)
            people[mh]['spouses'].append(fh)
        for k in kids:
            people[k]['parent1'] = fh
            people[k]['parent2'] = mh
            for par in (fh, mh):
                if par and k not in people[par]['children']:
                    people[par]['children'].append(k)
    return people


def build_nodes(people, batch, source_name):
    ids = {h: str(uuid.uuid4()) for h in people}
    nodes = []
    for h, p in people.items():
        misc = {'importBatch': batch, 'importSource': source_name, 'grampsId': p['grampsId']}
        if p['nick']:
            misc['nickname'] = p['nick']
        if not p['first']:
            misc['nameUnknown'] = True
        bday = p['birth'].get('date', '')
        nodes.append({
            'id': ids[h],
            'firstName': p['first'] or 'Unknown',
            'lastName': p['last'],
            'location': p['birth'].get('place', ''),
            'birthday': bday,
            'parent1': ids.get(p['parent1']),
            'parent2': ids.get(p['parent2']),
            'spouse': [json.dumps({'id': ids[s], 'status': 'current'}) for s in p['spouses']],
            'children': [ids[c] for c in p['children']],
            'birthDate': bday or None,
            'deathDate': p['death'].get('date') or None,
            'gender': p['gender'],
            'photoUrl': None,
            'bio': None,
            'claimedBy': None,
            'isPrivate': False,
            'misc': json.dumps(misc),
        })
    return nodes


def connect():
    here = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(os.path.join(here, '..', '.env'))
    drv = GraphDatabase.driver(toolenv.NEO4J_URI, auth=(toolenv.NEO4J_USER, toolenv.NEO4J_PASSWORD))
    return drv, toolenv.DATABASE


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file', nargs='?')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--batch', help='batch tag (default: gramps-<file name>)')
    ap.add_argument('--rollback', metavar='BATCH', help='delete every Person from this batch')
    a = ap.parse_args()

    drv, db = connect()
    try:
        with drv.session(database=db) as s:
            if a.rollback:
                tag = json.dumps({'importBatch': a.rollback})[1:-1]
                n = s.run("MATCH (p:Person) WHERE p.misc CONTAINS $tag DETACH DELETE p RETURN count(*) AS c",
                          tag=tag).single()['c']
                print(f'Deleted {n} people from batch {a.rollback}')
                return
            if not a.file:
                ap.error('file is required')
            source = os.path.basename(a.file)
            batch = a.batch or f'gramps-{os.path.splitext(source)[0]}'
            root, ns = read_gramps_xml(a.file)
            people = parse(root, ns)
            nodes = build_nodes(people, batch, source)

            tag = json.dumps({'importBatch': batch})[1:-1]
            existing = s.run("MATCH (p:Person) WHERE p.misc CONTAINS $tag RETURN count(*) AS c",
                             tag=tag).single()['c']
            if existing:
                sys.exit(f'Batch {batch} already imported ({existing} people). Roll it back first.')

            by_id = {n['id']: n for n in nodes}
            for n in sorted(nodes, key=lambda n: json.loads(n['misc'])['grampsId']):
                rel = []
                if n['parent1'] or n['parent2']:
                    rel.append('parents: ' + ' & '.join(
                        f"{by_id[x]['firstName']} {by_id[x]['lastName']}".strip()
                        for x in (n['parent1'], n['parent2']) if x))
                if n['spouse']:
                    rel.append('spouse: ' + ', '.join(
                        by_id[json.loads(x)['id']]['firstName'] for x in n['spouse']))
                print(f"{json.loads(n['misc'])['grampsId']}  {n['firstName']} {n['lastName']}"
                      f"  {n['gender'] or ''} {n['birthday']} {n['location']}  " + '; '.join(rel))
            print(f'\n{len(nodes)} people, batch tag: {batch}')
            if a.dry_run:
                print('Dry run: nothing written.')
                return
            link_keys = ('parent1', 'parent2', 'children', 'spouse')
            props = [{k: v for k, v in n.items() if k not in link_keys} for n in nodes]
            parent_rows = [{'p': n[f'parent{slot}'], 'c': n['id'], 'slot': slot}
                           for n in nodes for slot in (1, 2) if n[f'parent{slot}']]
            couples = {tuple(sorted((n['id'], json.loads(sp)['id']))) for n in nodes for sp in n['spouse']}
            spouse_rows = [{'a': a, 'b': b} for a, b in couples]

            def write(tx):
                tx.run("UNWIND $rows AS row CREATE (p:Person) SET p = row", rows=props).consume()
                tx.run("""UNWIND $rows AS row
                          MATCH (p:Person {id: row.p}), (c:Person {id: row.c})
                          CREATE (p)-[:PARENT_OF {id: randomUUID(), slot: row.slot}]->(c)""",
                       rows=parent_rows).consume()
                tx.run("""UNWIND $rows AS row
                          MATCH (a:Person {id: row.a}), (b:Person {id: row.b})
                          CREATE (a)-[:SPOUSE_OF {id: randomUUID(), status: 'current'}]->(b)""",
                       rows=spouse_rows).consume()

            s.execute_write(write)
            print(f'Imported {len(nodes)} people, {len(parent_rows)} parent links, '
                  f'{len(spouse_rows)} couples.')
    finally:
        drv.close()


if __name__ == '__main__':
    main()
