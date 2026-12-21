"""
Sign in with Google.

The browser shows Google's own sign-in button (Google Identity Services). Google hands it an
ID token, a JWT signed by Google, which the browser posts to POST /api/auth/google. Here we:

  1. check the token with Google's library: Google's signature, not expired, issued by Google,
     and made for OUR client id (GOOGLE_CLIENT_ID in backend/.env), and that Google has
     verified the email address
  2. find the account: first by Google's id for this person (googleSub), then by email
     (an existing account gets Google linked to it, and its old password hash is deleted
     unless PASSWORD_LOGIN is on), else create one. No passwords are ever stored.
  3. a new account claims the unclaimed profile whose recorded email matches, or gets a new
     profile with its name, like registering does
  4. return the app's own sign-in token, the same one email+password login returns

Nothing here reads or stores Google passwords or access tokens; only the ID token's claims.
"""
import logging
import os
import uuid
from datetime import datetime
from typing import Callable, Optional, Tuple

from config.config import Config

log = logging.getLogger(__name__)
ISSUERS = ('accounts.google.com', 'https://accounts.google.com')


class GoogleAuthError(Exception):
    def __init__(self, message: str, status: int = 401):
        super().__init__(message)
        self.status = status


def client_id() -> Optional[str]:
    return (os.getenv('GOOGLE_CLIENT_ID') or '').strip() or None


def _verify_with_google(credential: str, audience: str) -> dict:
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token
    return id_token.verify_oauth2_token(credential, google_requests.Request(), audience, clock_skew_in_seconds=60)


# Tests swap this for a fake (in-process only; the running server always asks Google)
verifier: Callable[[str, str], dict] = _verify_with_google


def check_token(credential) -> dict:
    """Google's verified claims for this ID token, or GoogleAuthError."""
    cid = client_id()
    if not cid:
        raise GoogleAuthError('Google sign-in is not set up on this server', 503)
    if not isinstance(credential, str) or not credential or len(credential) > 4096:
        raise GoogleAuthError('No Google sign-in token received', 400)
    try:
        claims = verifier(credential, cid)
    except ValueError as e:  # bad signature, expired, wrong audience...
        log.info('Rejected a Google token: %s', e)
        raise GoogleAuthError('Google sign-in could not be verified. Please try again.')
    if claims.get('aud') != cid:
        raise GoogleAuthError('That Google sign-in was made for a different app')
    if claims.get('iss') not in ISSUERS:
        raise GoogleAuthError('That sign-in did not come from Google')
    if not claims.get('sub'):
        raise GoogleAuthError('Google did not say who you are')
    if not claims.get('email') or claims.get('email_verified') not in (True, 'true'):
        raise GoogleAuthError('Your Google account has no verified email address', 403)
    return claims


def sign_in(service, claims: dict) -> Tuple[dict, bool]:
    """
    The account for these Google claims, created if needed.
    Returns (user node as dict, created?).
    """
    sub, email = claims['sub'], claims['email'].strip().lower()
    first = (claims.get('given_name') or claims.get('name') or email.split('@')[0]).strip()[:60]
    last = (claims.get('family_name') or '').strip()[:60]
    now = datetime.utcnow().isoformat()
    with service.driver.session(database=service.database) as s:
        found = s.run("MATCH (u:User {googleSub: $sub}) RETURN u", sub=sub).single()
        if found:
            return dict(found['u']), False
        found = s.run("MATCH (u:User) WHERE toLower(u.email) = $email RETURN u", email=email).single()
        if found:
            user = dict(found['u'])
            if user.get('googleSub') and user['googleSub'] != sub:
                raise GoogleAuthError('This email is linked to a different Google account', 409)
            # Google has verified this address, so it is safe to link it to the existing account.
            # Where sign-in is Google only, the old password hash is deleted: none are kept.
            drop = '' if Config.PASSWORD_LOGIN else ' REMOVE u.passwordHash'
            s.run("""MATCH (u:User {id: $id}) SET u.googleSub = $sub, u.emailVerified = true,
                     u.googleLinkedAt = $now""" + drop, id=user['id'], sub=sub, now=now).consume()
            user.update(googleSub=sub, emailVerified=True)
            return user, False
        user_id = str(uuid.uuid4())
        rec = s.run("""CREATE (u:User {id: $id, email: $email, googleSub: $sub, firstName: $first,
                                       lastName: $last, birthday: null, emailVerified: true,
                                       phoneVerified: false, createdAt: $now, signUpMethod: 'google'})
                       RETURN u""", id=user_id, email=email, sub=sub, first=first, last=last, now=now).single()
        user = dict(rec['u'])

    # A new account: claim the profile family already made for this email, else make one
    _claim_or_create_profile(service, user, email)
    return user, True


def _claim_or_create_profile(service, user: dict, email: str):
    with service.driver.session(database=service.database) as s:
        rec = s.run("""MATCH (p:Person) WHERE p.claimedBy IS NULL AND p.misc IS NOT NULL
                         AND toLower(p.misc) CONTAINS $quoted
                       RETURN p.id AS id, p.misc AS misc LIMIT 5""", quoted=f'"{email}"').data()
    import json
    for r in rec:
        try:
            misc = json.loads(r['misc'] or '{}')
        except ValueError:
            continue
        if (misc.get('email') or '').strip().lower() == email:
            misc['emailVerified'] = True
            service.update_person(r['id'], {'claimedBy': user['id'], 'misc': misc})
            return
    service.create_person({'firstName': user['firstName'], 'lastName': user.get('lastName') or '',
                           'birthday': '', 'claimedBy': user['id'],
                           'misc': {'email': email, 'emailVerified': True}}, user['id'])


def link(service, user_id: str, claims: dict) -> dict:
    """Add this Google account (and its verified email) to a signed-in account."""
    sub, email = claims['sub'], claims['email'].strip().lower()
    with service.driver.session(database=service.database) as s:
        other = s.run("""MATCH (u:User) WHERE (u.googleSub = $sub OR toLower(u.email) = $email) AND u.id <> $id
                         RETURN u.id AS id LIMIT 1""", sub=sub, email=email, id=user_id).single()
        if other:  # the same person may have two accounts: the caller can offer to join them
            err = GoogleAuthError('This Google account already has its own FamilyTree account', 409)
            err.other_id = other['id']
            raise err
        mine = s.run("MATCH (u:User {id: $id}) RETURN u.googleSub AS sub", id=user_id).single()
        if not mine:
            raise GoogleAuthError('Account not found', 404)
        if mine['sub'] and mine['sub'] != sub:
            raise GoogleAuthError('Your account is already linked to a different Google account', 409)
        rec = s.run("""MATCH (u:User {id: $id})
                       SET u.googleSub = $sub, u.email = $email, u.emailVerified = true,
                           u.googleLinkedAt = $now
                       RETURN u""", id=user_id, sub=sub, email=email,
                    now=datetime.utcnow().isoformat()).single()
    return dict(rec['u'])
