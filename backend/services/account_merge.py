"""
Joining two accounts that belong to the same person: one made by signing in with Google, the
other with a mobile number (or any two). It only ever runs after the person has proved both:
they are signed in to one account and have just signed in to the other's Google account or
phone number (api/routes.py, the /link routes with merge: true).

What happens:
  - The account that stays is the one they are signed in to, unless the other one is a site
    admin (ADMIN_USER_IDS): then that one stays, so admin rights are never lost.
  - The other account's sign-ins (Google, email, phone) move to it, so both still work.
  - Everything that names the other account - people and links it added, vouches, edits, its
    "Ask or tell" conversation, private pictures, invites, care of a profile - is rewritten
    to name the staying account. Account ids are random UUIDs, so this is an exact match.
  - If each account had claimed its own profile, the two profiles are the same person, so they
    are merged (services/neo4j_service.merge_persons); if that can't be done, the other profile
    stays in the tree, unclaimed, for the family to merge by hand.
  - The other account is deleted.
"""
import re
from datetime import datetime
from typing import Dict, Optional

from services import cache
from services.stewardship import admin_ids

IDENTITY = ('googleSub', 'email', 'emailVerified', 'googleLinkedAt', 'phoneSub', 'phone',
            'phoneVerified', 'phoneLinkedAt')
REL_TYPE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


class MergeError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def _user(s, user_id):
    rec = s.run("MATCH (u:User {id: $id}) RETURN u", id=user_id).single()
    return dict(rec['u']) if rec else None


def _profile(s, user_id) -> Optional[dict]:
    rec = s.run("""MATCH (p:Person {claimedBy: $u})
                   RETURN p.id AS id, trim(coalesce(p.firstName, '') + ' ' + coalesce(p.lastName, '')) AS name,
                          COUNT { (p)-[]-(:Person) } AS links
                   ORDER BY links DESC LIMIT 1""", u=user_id).single()
    return dict(rec) if rec else None


def summary(service, user_id: str) -> Dict:
    """What the person is told about the other account before they agree to merge it."""
    with service.driver.session(database=service.database) as s:
        u = _user(s, user_id)
        if not u:
            raise MergeError('Account not found', 404)
        p = _profile(s, user_id)
        added = s.run("MATCH (p:Person {createdBy: $u}) RETURN count(p) AS n", u=user_id).single()['n']
    how = ' and '.join(x for x in ['Google' if u.get('googleSub') else '', 'mobile number' if u.get('phoneSub') else '']
                       if x) or 'email'
    return {'name': f"{u.get('firstName') or ''} {u.get('lastName') or ''}".strip(), 'signIn': how,
            'profile': p['name'] if p else None, 'peopleAdded': added}


def merge(service, signed_in_id: str, other_id: str) -> Dict:
    """Join other_id into signed_in_id (or the reverse, to keep an admin). Returns
    {'userId': the account that stays, 'profilesMerged': bool, 'note': str or None}."""
    if signed_in_id == other_id:
        raise MergeError('These are already the same account', 400)
    keep_id, lose_id = signed_in_id, other_id
    if other_id in admin_ids() and signed_in_id not in admin_ids():
        keep_id, lose_id = other_id, signed_in_id

    with service.driver.session(database=service.database) as s:
        keep, lose = _user(s, keep_id), _user(s, lose_id)
        if not keep or not lose:
            raise MergeError('Account not found', 404)
        for sub, what in (('googleSub', 'Google accounts'), ('phoneSub', 'mobile numbers')):
            if keep.get(sub) and lose.get(sub) and keep[sub] != lose[sub]:
                raise MergeError(f'Both accounts already have their own {what}, so they cannot be joined')
        keep_profile, lose_profile = _profile(s, keep_id), _profile(s, lose_id)

        def work(tx):
            # the other account's profile becomes unclaimed now; it is merged in below
            if keep_profile and lose_profile:
                tx.run("MATCH (p:Person {id: $p}) REMOVE p.claimedBy", p=lose_profile['id']).consume()
            # every property, on any node or link, that names the other account
            rows = tx.run("""
                MATCH (n) WHERE NOT (n:User AND n.id = $old)
                UNWIND keys(n) AS k
                WITH n, k, n[k] AS v
                WHERE (valueType(v) STARTS WITH 'STRING' AND v CONTAINS $old)
                   OR (valueType(v) STARTS WITH 'LIST<STRING' AND any(x IN v WHERE x CONTAINS $old))
                RETURN elementId(n) AS e, k, v""", old=lose_id).data()
            rel_rows = tx.run("""
                MATCH ()-[r]->()
                UNWIND keys(r) AS k
                WITH r, k, r[k] AS v
                WHERE (valueType(v) STARTS WITH 'STRING' AND v CONTAINS $old)
                   OR (valueType(v) STARTS WITH 'LIST<STRING' AND any(x IN v WHERE x CONTAINS $old))
                RETURN elementId(r) AS e, k, v""", old=lose_id).data()

            def fixed(v):
                if isinstance(v, list):
                    out = []
                    for x in (y.replace(lose_id, keep_id) for y in v):
                        if not (x == keep_id and x in out):  # a vouch from both accounts counts once
                            out.append(x)
                    return out
                return v.replace(lose_id, keep_id)
            for r in rows:
                tx.run("MATCH (n) WHERE elementId(n) = $e SET n += $m", e=r['e'], m={r['k']: fixed(r['v'])}).consume()
            for r in rel_rows:
                tx.run("MATCH ()-[x]->() WHERE elementId(x) = $e SET x += $m", e=r['e'], m={r['k']: fixed(r['v'])}).consume()

            # links attached to the other account itself (its conversation and the like)
            for rel in tx.run("""MATCH (u:User {id: $old})-[r]-(o) WHERE o <> u
                                 RETURN type(r) AS t, startNode(r) = u AS out, elementId(o) AS o,
                                        properties(r) AS props""", old=lose_id).data():
                if not REL_TYPE.match(rel['t']):
                    continue
                pattern = '(k)-[r:%s]->(o)' if rel['out'] else '(o)-[r:%s]->(k)'
                tx.run(f"MATCH (k:User {{id: $keep}}), (o) WHERE elementId(o) = $o CREATE {pattern % rel['t']} SET r = $p",
                       keep=keep_id, o=rel['o'], p=rel['props']).consume()

            # the other account's sign-ins come along; then it is gone
            moved = {k: lose[k] for k in IDENTITY if lose.get(k) not in (None, '') and keep.get(k) in (None, '', False)}
            for name in ('firstName', 'lastName'):
                if not keep.get(name) and lose.get(name):
                    moved[name] = lose[name]
            moved['mergedAccounts'] = (keep.get('mergedAccounts') or []) + [lose_id]
            moved['mergedAt'] = datetime.utcnow().isoformat()
            tx.run("MATCH (u:User {id: $old}) DETACH DELETE u", old=lose_id).consume()
            tx.run("MATCH (u:User {id: $id}) SET u += $m", id=keep_id, m=moved).consume()

        s.execute_write(work)

    merged, note = False, None
    if keep_profile and lose_profile:
        try:
            service.merge_persons(keep_profile['id'], lose_profile['id'], keep_id)
            merged = True
        except Exception as e:  # the profiles stay apart: the family can merge them later
            note = (f"Your two profiles ({keep_profile['name']} and {lose_profile['name']}) could not be "
                    f"joined automatically: {e}. The second one is still in the tree, without an account.")
    cache.invalidate()
    return {'userId': keep_id, 'profilesMerged': merged, 'note': note}
