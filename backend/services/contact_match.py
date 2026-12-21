"""
"Is this you?": a relative recorded a phone number or email on a profile, and that number or
email already belongs to someone with an account.

Only the owner can answer, because only they proved the number (a texted code) or the email
(Google). They are asked once, in the app:
    "<relative> added your number to <name> in their family. Is this you?"
  - Yes: they become that person, exactly like accepting an invite (Invites.become): their own
    profile, if they have one, is merged into it and everyone they added comes along.
  - No: nothing changes, and whoever recorded the number is told it isn't that person's, without
    being told whose it is.
A match is never acted on without that answer: a mistyped digit must not join two families.

Matches are looked for when the owner opens the app (for_user), so it makes no difference
whether the number was recorded before or after they made their account. Each profile is asked
about once per account; a "no" is remembered.

A brand-new account is different: signing up with a recorded number or email simply takes that
profile (phone_auth / google_auth), since there is no other profile to merge.

Stored as (:ContactMatch {id, personId, userId, via, addedBy, createdAt, status,
answeredAt, seenByAdder}); status is pending, accepted, declined or gone.
"""
import json
import time
import uuid
from typing import Optional

from services import cache
from services.invites import Invites, InviteError, _name
from services.neo4j_service import is_deceased
from services.phone_auth import same_phone


class MatchError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _misc(p: dict) -> dict:
    try:
        m = json.loads(p.get('misc') or '{}')
    except (TypeError, ValueError):
        return {}
    return m if isinstance(m, dict) else {}


class ContactMatches:
    def __init__(self, service):
        self.service = service
        self.invites = Invites(service)

    def _session(self):
        return self.service.driver.session(database=self.service.database)

    # ---- finding matches -----------------------------------------------------------------
    @staticmethod
    def _via(p: dict, user: dict) -> Optional[str]:
        """'phone' or 'email' if this profile's recorded contact is this account's verified one."""
        m = _misc(p)
        if user.get('phone') and user.get('phoneVerified') and same_phone(m.get('phone'), user['phone']):
            return 'phone'
        email = (user.get('email') or '').strip().lower()
        if email and (user.get('emailVerified') or user.get('googleSub')) \
                and str(m.get('email') or '').strip().lower() == email:
            return 'email'
        return None

    def _find(self, user: dict) -> None:
        """Record a pending match for each unclaimed, living profile carrying this account's
        number or email that it hasn't been asked about yet."""
        with self._session() as s:
            rows = s.run("""
                MATCH (p:Person)
                WHERE p.claimedBy IS NULL AND p.misc IS NOT NULL
                  AND (p.misc CONTAINS '"phone"' OR p.misc CONTAINS '"email"')
                  AND NOT EXISTS { MATCH (c:ContactMatch {personId: p.id, userId: $u}) }
                RETURN properties(p) AS p""", u=user['id']).data()
            for r in rows:
                p = dict(r['p'])
                via = self._via(p, user)
                if not via or is_deceased(p):
                    continue
                s.run("""MERGE (c:ContactMatch {personId: $p, userId: $u})
                         ON CREATE SET c.id = $id, c.via = $via, c.addedBy = $by,
                                       c.createdAt = $now, c.status = 'pending'""",
                      p=p['id'], u=user['id'], id=str(uuid.uuid4()), via=via,
                      by=p.get('contactAddedBy') or p.get('createdBy'), now=time.time()).consume()

    def for_user(self, user_id: str) -> dict:
        """What to show this person: questions for them, and answers to numbers they recorded."""
        with self._session() as s:
            rec = s.run("MATCH (u:User {id: $u}) RETURN properties(u) AS u", u=user_id).single()
        if not rec:
            return {'questions': [], 'notes': []}
        self._find(dict(rec['u']))
        with self._session() as s:
            asks = s.run("""
                MATCH (c:ContactMatch {userId: $u, status: 'pending'})
                MATCH (p:Person {id: c.personId}) WHERE p.claimedBy IS NULL
                OPTIONAL MATCH (by:User {id: c.addedBy})
                OPTIONAL MATCH (mine:Person {claimedBy: $u})
                RETURN c.id AS id, c.via AS via, properties(p) AS p,
                       by.firstName AS byFirst, by.lastName AS byLast, mine IS NOT NULL AS hasProfile
                ORDER BY c.createdAt""", u=user_id).data()
            notes = s.run("""
                MATCH (c:ContactMatch {addedBy: $u, status: 'declined'})
                WHERE coalesce(c.seenByAdder, false) = false
                MATCH (p:Person {id: c.personId})
                RETURN c.id AS id, c.via AS via, properties(p) AS p""", u=user_id).data()
        questions = []
        for a in asks:
            p = dict(a['p'])
            if is_deceased(p):
                continue
            by = f"{a['byFirst'] or ''} {a['byLast'] or ''}".strip()
            questions.append({'id': a['id'], 'via': a['via'], 'personName': _name(p),
                              'addedBy': by or 'A relative', 'willMerge': a['hasProfile']})
        return {'questions': questions,
                'notes': [{'id': n['id'], 'via': n['via'], 'personName': _name(dict(n['p']))}
                          for n in notes]}

    # ---- answering ---------------------------------------------------------------------
    def answer(self, match_id: str, user_id: str, yes: bool) -> dict:
        with self._session() as s:
            rec = s.run("""MATCH (c:ContactMatch {id: $id})
                           OPTIONAL MATCH (p:Person {id: c.personId})
                           OPTIONAL MATCH (u:User {id: c.userId})
                           RETURN properties(c) AS c, properties(p) AS p, properties(u) AS u""",
                        id=match_id).single()
        if not rec or not rec['c'] or rec['c'].get('userId') != user_id:
            raise MatchError('Nothing to answer here.', 404)
        c, p = dict(rec['c']), dict(rec['p'] or {})
        if c.get('status') != 'pending':
            raise MatchError('This was already answered.', 409)
        still = p and not p.get('claimedBy') and not is_deceased(p) and self._via(p, dict(rec['u'] or {}))
        if not still:
            self._set(match_id, 'gone')
            raise MatchError('That profile has changed since; there is nothing to do.', 410)
        if not yes:
            self._set(match_id, 'declined')
            return {'success': True, 'declined': True}
        try:
            result = self.invites.become(p, user_id)
        except InviteError as e:
            raise MatchError(str(e), e.status)
        self._set(match_id, 'accepted')
        with self._session() as s:  # nobody else can be this person now
            s.run("""MATCH (c:ContactMatch {personId: $p, status: 'pending'}) WHERE c.id <> $id
                     SET c.status = 'gone'""", p=p['id'], id=match_id).consume()
        cache.invalidate()
        return result

    def seen(self, match_id: str, user_id: str) -> dict:
        """Whoever recorded the number has read that it isn't that person's."""
        with self._session() as s:
            rec = s.run("""MATCH (c:ContactMatch {id: $id, addedBy: $u}) SET c.seenByAdder = true
                           RETURN c.id AS id""", id=match_id, u=user_id).single()
        if not rec:
            raise MatchError('Nothing to dismiss here.', 404)
        return {'success': True}

    def _set(self, match_id: str, status: str) -> None:
        with self._session() as s:
            s.run("MATCH (c:ContactMatch {id: $id}) SET c.status = $st, c.answeredAt = $now",
                  id=match_id, st=status, now=time.time()).consume()
