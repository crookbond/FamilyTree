"""
Invites: the only way to become someone who is already in the tree.

Nobody can search the tree and claim a profile. A relative makes an invite link for one
specific person and sends it however they like (WhatsApp, SMS, email). Whoever opens it, signs
in and says "yes, this is me" becomes that person:
  - with no profile of their own yet, they simply take the invited profile;
  - having already started their own tree, their profile is merged into the invited one, and
    everyone they added comes along (Neo4jService.merge_persons).

Who may invite for a person (living, not yet claimed by anyone):
  - whoever added that profile,
  - a close relative with an account: parent, child, brother or sister, or spouse,
  - the site admin (ADMIN_USER_IDS).

(Signing in with an email or phone number that a relative recorded on a profile also takes
that profile, see google_auth/phone_auth: recording someone's contact details is an invite too.
Someone who already has an account is asked "Is this you?" instead: services/contact_match.py.)

Stored as (:ClaimInvite {token, personId, createdBy, createdAt, expiresAt, status}).
One link per person at a time: asking again returns the same link until it is used or expires.
"""
import secrets
import time
from typing import Optional

from services.neo4j_service import is_deceased
from services.stewardship import admin_ids

VALID_DAYS = 14
NOT_FLAGGED = 'size(coalesce({r}.flaggedBy, [])) = 0'


class InviteError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _name(p: dict) -> str:
    return f"{p.get('firstName') or ''} {p.get('lastName') or ''}".strip() or 'this person'


class Invites:
    def __init__(self, service):
        self.service = service

    def _session(self):
        return self.service.driver.session(database=self.service.database)

    def _person(self, person_id: str) -> Optional[dict]:
        with self._session() as s:
            rec = s.run("MATCH (p:Person {id: $id}) RETURN properties(p) AS p", id=person_id).single()
        return dict(rec['p']) if rec else None

    def _invite(self, token: str) -> Optional[dict]:
        with self._session() as s:
            rec = s.run("MATCH (i:ClaimInvite {token: $t}) RETURN properties(i) AS i", t=token or '').single()
        return dict(rec['i']) if rec else None

    def _close_relative(self, person_id: str, user_id: str) -> bool:
        """Is user_id's own profile this person's parent, child, sibling or spouse?"""
        query = f"""
            MATCH (me:Person {{claimedBy: $u}}), (p:Person {{id: $id}})
            RETURN EXISTS {{ MATCH (me)-[r:PARENT_OF]-(p) WHERE {NOT_FLAGGED.format(r='r')} }}
                OR EXISTS {{ MATCH (me)-[r:SPOUSE_OF]-(p) WHERE {NOT_FLAGGED.format(r='r')} }}
                OR EXISTS {{ MATCH (me)<-[r1:PARENT_OF]-(:Person)-[r2:PARENT_OF]->(p)
                             WHERE {NOT_FLAGGED.format(r='r1')} AND {NOT_FLAGGED.format(r='r2')} }} AS close
        """
        with self._session() as s:
            rec = s.run(query, u=user_id, id=person_id).single()
        return bool(rec and rec['close'])

    # ---- making a link -----------------------------------------------------------------
    def blocker(self, person_id: str, user_id: str) -> Optional[str]:
        """Why user_id may not invite someone to be this person, or None if they may."""
        p = self._person(person_id)
        if not p:
            return 'Person not found'
        if p.get('claimedBy'):
            return f"{_name(p)} already has an account"
        if is_deceased(p):
            return f"{_name(p)} has passed away, so there is nobody to invite"
        if user_id in admin_ids() or p.get('createdBy') == user_id or self._close_relative(person_id, user_id):
            return None
        return (f"Only whoever added {_name(p)}, or their parent, child, brother, sister or spouse, "
                "can invite them")

    def create(self, person_id: str, user_id: str) -> dict:
        why = self.blocker(person_id, user_id)
        if why:
            raise InviteError(why, 404 if why == 'Person not found' else 403)
        now = time.time()
        with self._session() as s:
            rec = s.run("""MATCH (i:ClaimInvite {personId: $p, status: 'pending'}) WHERE i.expiresAt > $now
                           RETURN properties(i) AS i ORDER BY i.createdAt DESC LIMIT 1""",
                        p=person_id, now=now).single()
            if rec:
                return self._public(dict(rec['i']))
            inv = {'token': secrets.token_urlsafe(18), 'personId': person_id, 'createdBy': user_id,
                   'createdAt': now, 'expiresAt': now + VALID_DAYS * 86400, 'status': 'pending'}
            s.run("CREATE (i:ClaimInvite) SET i = $inv", inv=inv).consume()
        return self._public(inv)

    def cancel(self, token: str, user_id: str) -> dict:
        inv = self._invite(token)
        if not inv:
            raise InviteError('Invite not found', 404)
        if inv['createdBy'] != user_id and user_id not in admin_ids():
            raise InviteError('Only whoever made this invite can cancel it', 403)
        with self._session() as s:
            s.run("MATCH (i:ClaimInvite {token: $t}) SET i.status = 'cancelled'", t=token).consume()
        return {'cancelled': True}

    @staticmethod
    def _public(inv: dict) -> dict:
        return {'token': inv['token'], 'personId': inv['personId'], 'expiresAt': inv['expiresAt']}

    # ---- opening a link ----------------------------------------------------------------
    def _check(self, token: str):
        """The invite and its person, or InviteError saying why the link no longer works."""
        inv = self._invite(token)
        if not inv or inv.get('status') == 'cancelled':
            raise InviteError('This invite link is not valid. Ask your relative for a new one.', 404)
        if inv.get('status') == 'accepted':
            raise InviteError('This invite has already been used.', 410)
        if inv.get('expiresAt', 0) < time.time():
            raise InviteError('This invite has expired. Ask your relative for a new one.', 410)
        p = self._person(inv['personId'])
        if not p:
            raise InviteError('The person this invite was for is no longer in the tree.', 410)
        if p.get('claimedBy'):
            raise InviteError(f"{_name(p)} already has an account.", 410)
        return inv, p

    def info(self, token: str, user_id: Optional[str] = None) -> dict:
        """What the invite page shows: who invited you, as whom, and (signed in) what will happen."""
        inv, p = self._check(token)
        with self._session() as s:
            by = s.run("MATCH (u:User {id: $u}) RETURN u.firstName AS f, u.lastName AS l", u=inv['createdBy']).single()
        out = {'personId': p['id'], 'personName': _name(p),
               'invitedBy': f"{(by or {}).get('f') or ''} {(by or {}).get('l') or ''}".strip() or 'A relative',
               'expiresAt': inv['expiresAt']}
        if user_id:
            mine = self.service.find_person_claimed_by(user_id)
            if mine:
                with self._session() as s:
                    rec = s.run("""MATCH (me:Person {id: $id})
                                   OPTIONAL MATCH (me)-[:PARENT_OF|SPOUSE_OF]-(o:Person)
                                   RETURN properties(me) AS me, count(DISTINCT o) AS links""", id=mine).single()
                out['mode'] = 'merge'
                out['yourProfile'] = {'id': mine, 'name': _name(dict(rec['me'])), 'links': rec['links']}
            else:
                out['mode'] = 'claim'
        return out

    def become(self, p: dict, user_id: str) -> dict:
        """user_id becomes person p: takes the profile, or has their own profile merged into it
        (everyone they added comes along). Open invite links for p stop working.
        Also used by services/contact_match.py when someone says "yes, this is me"."""
        mine = self.service.find_person_claimed_by(user_id)
        if mine == p['id']:
            raise InviteError('This is already you.', 409)
        if mine:
            result = self.service.merge_persons(p['id'], mine, user_id)
            kept = result['keptId']
        else:
            self.service.update_person(p['id'], {'claimedBy': user_id}, user_id)
            result, kept = {}, p['id']
        with self._session() as s:
            s.run("""MATCH (i:ClaimInvite {personId: $p, status: 'pending'}) SET i.status = 'cancelled'""",
                  p=p['id']).consume()
        return {'success': True, 'personId': kept, 'merged': bool(mine),
                **({'skippedLinks': result['skippedLinks']} if result.get('skippedLinks') else {})}

    def accept(self, token: str, user_id: str) -> dict:
        inv, p = self._check(token)
        with self._session() as s:  # mark it used first, so become() doesn't cancel it
            s.run("""MATCH (i:ClaimInvite {token: $t})
                     SET i.status = 'accepted', i.acceptedBy = $u, i.acceptedAt = $now""",
                  t=token, u=user_id, now=time.time()).consume()
        try:
            return self.become(p, user_id)
        except Exception:
            with self._session() as s:
                s.run("MATCH (i:ClaimInvite {token: $t}) SET i.status = 'pending' REMOVE i.acceptedBy, i.acceptedAt",
                      t=token).consume()
            raise
