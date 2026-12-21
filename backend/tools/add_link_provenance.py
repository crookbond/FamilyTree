"""
Give existing PARENT_OF / SPOUSE_OF links the provenance fields used for verification:
createdBy, createdAt, source, vouchedBy, rejectedBy, flaggedBy, history.

  Links between two people from a Gramps import  -> source 'gramps-import',
      credited to (and vouched by) the user who owns the imported tree (--gramps-owner)
  Every other link                               -> source 'legacy', no vouches

Only links without createdAt are touched, so it is safe to run twice.

  python tools/add_link_provenance.py                       # dry run
  python tools/add_link_provenance.py --apply --gramps-owner <userId>
  python tools/add_link_provenance.py --rollback            # remove the fields again
"""
import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import toolenv  # noqa: E402,F401  picks prod (default) or --test database
from neo4j import GraphDatabase  # noqa: E402
from config.config import Config  # noqa: E402

FIELDS = ['createdBy', 'createdAt', 'source', 'vouchedBy', 'rejectedBy', 'flaggedBy', 'history']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--rollback', action='store_true')
    ap.add_argument('--gramps-owner', help='user id credited with Gramps-imported links')
    args = ap.parse_args()

    uri = toolenv.NEO4J_URI
    driver = GraphDatabase.driver(uri, auth=(Config.NEO4J_USER, Config.NEO4J_PASSWORD))
    with driver.session(database=toolenv.DATABASE) as s:
        if args.rollback:
            n = s.run("MATCH ()-[r:PARENT_OF|SPOUSE_OF]->() WHERE r.source IN ['gramps-import', 'legacy'] "
                      f"REMOVE {', '.join('r.' + f for f in FIELDS)} RETURN count(r) AS n").single()['n']
            print(f'Removed provenance from {n} links')
            return

        rows = s.run("""
            MATCH (a:Person)-[r:PARENT_OF|SPOUSE_OF]->(b:Person) WHERE r.createdAt IS NULL
            RETURN r.id AS id, a.misc CONTAINS '"importBatch": "gramps-' AND b.misc CONTAINS '"importBatch": "gramps-' AS gramps
            """).data()
        gramps = [r['id'] for r in rows if r['gramps']]
        legacy = [r['id'] for r in rows if not r['gramps']]
        print(f'Links without provenance: {len(rows)}  (Gramps import: {len(gramps)}, legacy: {len(legacy)})')
        if gramps and not args.gramps_owner:
            print('Pass --gramps-owner <userId> to credit the Gramps-imported links.')
        if args.gramps_owner:
            ok = s.run("MATCH (u:User {id: $id}) RETURN u.firstName AS n", id=args.gramps_owner).single()
            if not ok:
                sys.exit('No user with that id')
            print(f"Gramps links credited to user {ok['n']}")
        if not args.apply:
            print('Dry run: nothing written. Re-run with --apply.')
            return

        now = datetime.utcnow().isoformat()

        def write(ids, source, owner, note):
            event = json.dumps({'at': now, 'by': owner, 'action': 'created', 'note': note})
            return s.run("""
                UNWIND $ids AS id MATCH ()-[r:PARENT_OF|SPOUSE_OF {id: id}]->()
                SET r.createdBy = $owner, r.createdAt = $now, r.source = $source,
                    r.vouchedBy = CASE WHEN $owner IS NULL THEN [] ELSE [$owner] END,
                    r.rejectedBy = [], r.flaggedBy = [], r.history = [$event]
                RETURN count(r) AS n""", ids=ids, owner=owner, now=now, source=source, event=event).single()['n']

        if args.gramps_owner:
            print('Gramps links updated:', write(gramps, 'gramps-import', args.gramps_owner,
                                                 'imported from a Gramps family tree'))
        print('Legacy links updated:', write(legacy, 'legacy', None, 'added before link verification existed'))
    driver.close()


if __name__ == '__main__':
    main()
