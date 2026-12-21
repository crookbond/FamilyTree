"""
Who may change a deceased relative's profile, and how disagreements are settled.

A deceased profile that no account has claimed may be changed only by:
  - a descendant (child, grandchild, ...), a sibling (shares a parent) or a current spouse,
    found through the family links. A link someone has flagged as wrong doesn't count.
  - the site admin (ADMIN_USER_IDS in .env).

Each such profile has a steward: whoever the family chose, else the person who added the
profile, else nobody, as long as they still qualify. A closer relative (spouse or child
before grandchild or sibling) may take over, and a steward may hand over to another relative.

Any qualifying relative may dispute a detail, proposing another value. While a dispute is
open, only the steward or the admin may change that detail. The steward settles it, unless
they are part of it (they raised it, or theirs is the value in question): then only the admin.

Every change to any profile is kept (PersonEdit nodes, see Neo4jService.update_person),
so a change can be undone by anyone allowed to edit the profile.
"""
import json
import os
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from services.neo4j_service import DETAIL_PROPS, HISTORY_FIELDS, is_deceased

MAX_DEPTH = 12
DISPUTABLE = ('firstName', 'lastName', 'birthday', 'birthDate', 'deathDate', 'gender', 'bio',
              'location') + DETAIL_PROPS
NOT_FLAGGED = 'size(coalesce({r}.flaggedBy, [])) = 0'


class CareError(Exception):
    def __init__(self, message: str, status: int = 403):
        super().__init__(message)
        self.status = status


def admin_ids() -> set:
    return {x.strip() for x in os.getenv('ADMIN_USER_IDS', '').split(',') if x.strip()}


def relation_label(kind: str, rank: int) -> str:
    if kind != 'descendant':
        return kind
    if rank == 1:
        return 'child'
    if rank == 2:
        return 'grandchild'
    return 'great-' * (rank - 2) + 'grandchild'


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Stewardship:
    def __init__(self, service):
        self.service = service

    def _session(self):
        return self.service.driver.session(database=self.service.database)

    # ---- who qualifies ---------------------------------------------------------------------
    def relatives(self, person_id: str) -> List[dict]:
        """Account holders who may change this deceased person's profile, closest first.
        rank: 1 spouse or child, 2 sibling or grandchild, 3 great-grandchild, ..."""
        query = f"""
            MATCH (p:Person {{id: $id}})
            CALL {{
                WITH p
                MATCH path = (p)-[:PARENT_OF*1..{MAX_DEPTH}]->(q:Person)
                WHERE q.claimedBy IS NOT NULL
                  AND all(r IN relationships(path) WHERE {NOT_FLAGGED.format(r='r')})
                RETURN q, length(path) AS rank, 'descendant' AS kind
              UNION
                WITH p
                MATCH (p)-[s:SPOUSE_OF]-(q:Person)
                WHERE q.claimedBy IS NOT NULL AND coalesce(s.status, 'current') = 'current'
                  AND {NOT_FLAGGED.format(r='s')}
                RETURN q, 1 AS rank, 'spouse' AS kind
              UNION
                WITH p
                MATCH (par:Person)-[r1:PARENT_OF]->(p), (par)-[r2:PARENT_OF]->(q:Person)
                WHERE q <> p AND q.claimedBy IS NOT NULL
                  AND {NOT_FLAGGED.format(r='r1')} AND {NOT_FLAGGED.format(r='r2')}
                RETURN q, 2 AS rank, 'sibling' AS kind
            }}
            WITH q, rank, kind ORDER BY rank
            WITH q, collect({{rank: rank, kind: kind}})[0] AS best
            RETURN q.claimedBy AS userId, q.id AS personId,
                   trim(coalesce(q.firstName, '') + ' ' + coalesce(q.lastName, '')) AS name,
                   best.rank AS rank, best.kind AS kind
            ORDER BY rank, name
        """
        with self._session() as s:
            rows = [dict(r) for r in s.run(query, id=person_id)]
        for r in rows:
            r['relation'] = relation_label(r.pop('kind'), r['rank'])
        return rows

    def _node(self, person_id: str) -> Optional[dict]:
        with self._session() as s:
            rec = s.run("MATCH (p:Person {id: $id}) RETURN properties(p) AS p", id=person_id).single()
        return dict(rec['p']) if rec else None

    @staticmethod
    def applies(node: dict) -> bool:
        """The relatives-only rule covers deceased profiles no account has claimed."""
        return bool(node) and is_deceased(node) and not node.get('claimedBy')

    @staticmethod
    def _steward(node: dict, relatives: List[dict]) -> Optional[dict]:
        by_id = {r['userId']: r for r in relatives}
        for candidate in (node.get('stewardId'), node.get('createdBy')):
            if candidate in by_id:
                return by_id[candidate]
        return None

    def _context(self, person_id: str, user_id: str):
        node = self._node(person_id)
        if not node:
            raise CareError('Person not found', 404)
        rel = self.relatives(person_id) if self.applies(node) else []
        steward = self._steward(node, rel)
        mine = next((r for r in rel if r['userId'] == user_id), None)
        return node, rel, steward, mine

    # ---- editing ---------------------------------------------------------------------------
    def edit_blocker(self, person_id: str, user_id: str, fields: List[str]) -> Optional[str]:
        """Why user_id may not change these fields of this profile, or None if they may."""
        node = self._node(person_id)
        if not self.applies(node):
            return None
        is_admin = user_id in admin_ids()
        rel = self.relatives(person_id)
        mine = next((r for r in rel if r['userId'] == user_id), None)
        if not mine and not is_admin:
            return (f"Only {node.get('firstName') or 'their'}'s children, grandchildren, siblings or "
                    "spouse can change a profile of someone who has passed away.")
        steward = self._steward(node, rel)
        if is_admin or (steward and steward['userId'] == user_id):
            return None
        locked = sorted(set(fields) & set(self._open_dispute_fields(person_id)))
        if locked:
            return ('These details are disputed; only the steward can change them until the dispute '
                    'is settled: ' + ', '.join(locked))
        return None

    def _open_dispute_fields(self, person_id: str) -> List[str]:
        with self._session() as s:
            return [r['f'] for r in s.run(
                "MATCH (d:Dispute {status: 'open'})-[:DISPUTE_OF]->(:Person {id: $id}) RETURN d.field AS f",
                id=person_id)]

    # ---- the view --------------------------------------------------------------------------
    def care(self, person_id: str, user_id: str) -> dict:
        node, rel, steward, mine = self._context(person_id, user_id)
        is_admin = user_id in admin_ids()
        applies = self.applies(node)
        is_steward = bool(steward and steward['userId'] == user_id)
        owner = node.get('claimedBy')
        can_edit = (owner == user_id) if owner else (not applies or bool(mine) or is_admin)
        out = {
            'applies': applies,
            'canEdit': can_edit,
            'isAdmin': is_admin,
            'me': {'relation': mine['relation'], 'rank': mine['rank']} if mine else None,
            'steward': {k: steward[k] for k in ('userId', 'name', 'relation')} if steward else None,
            'isSteward': is_steward,
            'canTakeOver': bool(applies and mine and not is_steward and
                                (not steward or mine['rank'] < steward['rank'])),
            'canHandOver': bool(applies and (is_steward or is_admin)),
            'relatives': [{k: r[k] for k in ('userId', 'name', 'relation')} for r in rel]
            if applies and (is_steward or is_admin) else [],
            'canDispute': bool(applies and (mine or is_admin)),
            'disputes': self._disputes(person_id, user_id, steward, is_admin) if applies else [],
            'history': self._history(person_id, user_id, can_edit),
        }
        return out

    def _names(self, s, user_ids) -> dict:
        rows = s.run("""
            UNWIND $ids AS uid
            OPTIONAL MATCH (u:User {id: uid})
            OPTIONAL MATCH (p:Person {claimedBy: uid})
            RETURN uid, coalesce(trim(coalesce(p.firstName, '') + ' ' + coalesce(p.lastName, '')),
                                 trim(coalesce(u.firstName, '') + ' ' + coalesce(u.lastName, ''))) AS name
            """, ids=list({i for i in user_ids if i}))
        return {r['uid']: (r['name'] or 'Someone') for r in rows}

    def _history(self, person_id: str, user_id: str, can_edit: bool, limit: int = 30) -> List[dict]:
        with self._session() as s:
            rows = [dict(r) for r in s.run("""
                MATCH (e:PersonEdit)-[:EDIT_OF]->(:Person {id: $id})
                RETURN e.id AS id, e.at AS at, e.by AS by, e.changes AS changes, e.undoes AS undoes
                ORDER BY e.at DESC LIMIT $limit""", id=person_id, limit=limit)]
            names = self._names(s, [r['by'] for r in rows])
        for r in rows:
            r['changes'] = json.loads(r['changes'] or '[]')
            r['byName'] = 'You' if r['by'] == user_id else names.get(r['by'], 'Someone')
            r['canUndo'] = can_edit
            r.pop('by')
        return rows

    def _disputes(self, person_id, user_id, steward, is_admin) -> List[dict]:
        with self._session() as s:
            rows = [dict(r) for r in s.run("""
                MATCH (d:Dispute {status: 'open'})-[:DISPUTE_OF]->(p:Person {id: $id})
                RETURN d.id AS id, d.field AS field, d.value AS value, d.note AS note, d.by AS by,
                       d.at AS at, p[d.field] AS current
                ORDER BY d.at""", id=person_id)]
            names = self._names(s, [r['by'] for r in rows])
        for r in rows:
            r['byName'] = 'You' if r['by'] == user_id else names.get(r['by'], 'Someone')
            r['mine'] = r['by'] == user_id
            r['canResolve'] = is_admin or bool(
                steward and steward['userId'] == user_id and not self._steward_is_party(person_id, r, steward))
            r['needsAdmin'] = bool(steward and self._steward_is_party(person_id, r, steward))
            r.pop('by')
        return rows

    def _steward_is_party(self, person_id: str, dispute: dict, steward: dict) -> bool:
        if dispute.get('by') == steward['userId']:
            return True
        with self._session() as s:
            rec = s.run("""
                MATCH (e:PersonEdit)-[:EDIT_OF]->(:Person {id: $id})
                WHERE any(c IN e.fields WHERE c = $field)
                RETURN e.by AS by ORDER BY e.at DESC LIMIT 1""",
                        id=person_id, field=dispute['field']).single()
        return bool(rec and rec['by'] == steward['userId'])

    # ---- steward ---------------------------------------------------------------------------
    def take_over(self, person_id: str, user_id: str) -> None:
        node, rel, steward, mine = self._context(person_id, user_id)
        if not self.applies(node):
            raise CareError('Only the profile of someone who has passed away has a steward', 400)
        is_admin = user_id in admin_ids()
        if not mine and not is_admin:
            raise CareError('Only a child, grandchild, sibling or spouse can look after this profile')
        if steward and steward['userId'] == user_id:
            return
        if steward and not is_admin and mine['rank'] >= steward['rank']:
            raise CareError(f"{steward['name']} ({steward['relation']}) already looks after this profile; "
                            "only a closer relative can take over. Ask them to hand it over.")
        self._set_steward(person_id, user_id)

    def hand_over(self, person_id: str, user_id: str, to_user: str) -> None:
        node, rel, steward, mine = self._context(person_id, user_id)
        if not self.applies(node):
            raise CareError('Only the profile of someone who has passed away has a steward', 400)
        if not (user_id in admin_ids() or (steward and steward['userId'] == user_id)):
            raise CareError('Only the steward can hand this profile over')
        if to_user not in {r['userId'] for r in rel}:
            raise CareError('They must be a child, grandchild, sibling or spouse with an account', 400)
        self._set_steward(person_id, to_user)

    def _set_steward(self, person_id: str, user_id: str) -> None:
        with self._session() as s:
            s.run("MATCH (p:Person {id: $id}) SET p.stewardId = $uid", id=person_id, uid=user_id).consume()

    # ---- disputes --------------------------------------------------------------------------
    def open_dispute(self, person_id: str, user_id: str, field: str, value, note: str = '') -> dict:
        node, rel, steward, mine = self._context(person_id, user_id)
        if not self.applies(node):
            raise CareError('Disputes are for profiles of people who have passed away; '
                            'edit this profile instead', 400)
        if not mine and user_id not in admin_ids():
            raise CareError('Only a child, grandchild, sibling or spouse can dispute this profile')
        if field not in DISPUTABLE:
            raise CareError('That detail cannot be disputed', 400)
        clean = self.service.clean_value(field, value)
        if clean == node.get(field):
            raise CareError('That is already what the profile says', 400)
        note = (note or '').strip()[:500]
        if field in self._open_dispute_fields(person_id):
            raise CareError('That detail is already disputed; wait until it is settled', 409)
        d = {'id': str(uuid.uuid4()), 'field': field, 'value': clean, 'note': note, 'by': user_id,
             'at': _now(), 'status': 'open'}
        with self._session() as s:
            s.run("MATCH (p:Person {id: $id}) CREATE (d:Dispute)-[:DISPUTE_OF]->(p) SET d = $d",
                  id=person_id, d=d).consume()
        return d

    def settle(self, person_id: str, dispute_id: str, user_id: str, decision: str) -> None:
        """decision: accept (use the proposed value), keep (keep the profile as it is),
        withdraw (only whoever raised it)."""
        node, rel, steward, mine = self._context(person_id, user_id)
        with self._session() as s:
            rec = s.run("""
                MATCH (d:Dispute {id: $did, status: 'open'})-[:DISPUTE_OF]->(:Person {id: $id})
                RETURN properties(d) AS d""", did=dispute_id, id=person_id).single()
        if not rec:
            raise CareError('That dispute is not open', 404)
        d = dict(rec['d'])
        if decision == 'withdraw':
            if d['by'] != user_id:
                raise CareError('Only whoever raised a dispute can withdraw it')
        elif decision in ('accept', 'keep'):
            is_admin = user_id in admin_ids()
            if not is_admin:
                if not steward or steward['userId'] != user_id:
                    raise CareError('Only the steward settles disputes')
                if self._steward_is_party(person_id, d, steward):
                    raise CareError('You are part of this dispute, so the site admin settles it')
            if decision == 'accept':
                self.service.update_person(person_id, {d['field']: d['value']}, user_id)
        else:
            raise CareError('decision must be accept, keep or withdraw', 400)
        status = {'accept': 'accepted', 'keep': 'kept', 'withdraw': 'withdrawn'}[decision]
        with self._session() as s:
            s.run("MATCH (d:Dispute {id: $did}) SET d.status = $st, d.settledBy = $uid, d.settledAt = $at",
                  did=dispute_id, st=status, uid=user_id, at=_now()).consume()

    # ---- undo ------------------------------------------------------------------------------
    def undo(self, person_id: str, edit_id: str, user_id: str):
        with self._session() as s:
            rec = s.run("""
                MATCH (e:PersonEdit {id: $eid})-[:EDIT_OF]->(:Person {id: $id})
                RETURN e.changes AS changes""", eid=edit_id, id=person_id).single()
        if not rec:
            raise CareError('That change was not found', 404)
        back = {c['field']: c['from'] for c in json.loads(rec['changes'] or '[]') if c['field'] in HISTORY_FIELDS}
        if not back:
            raise CareError('Nothing to undo', 400)
        return back
