"""
Sign in with a phone number (a code sent by text), through Firebase Authentication.

The browser asks Firebase to text a code to the number, the person types it in, and Firebase
gives the browser an ID token: a JWT signed by Google that says "this person controls
+91...". The browser posts it to POST /api/auth/phone. Here we:

  1. check the token with Google's library: Google's signature, not expired, made for OUR
     Firebase project (FIREBASE_PROJECT_ID in backend/.env), and that it carries a phone number
  2. find the account by Firebase's id for this person (phoneSub), then by the phone number;
     else, for a new person, ask for their name first (needName), then create the account
  3. a new account claims the unclaimed profile whose recorded phone matches, or gets a new
     profile with its name
  4. return the app's own sign-in token, like Google sign-in does

A signed-in user can also link a phone number to their account (POST /api/auth/phone/link),
so the same account opens with Google or with the phone. No passwords or codes are stored;
Firebase sends and checks the codes.
"""
import json
import logging
import os
import re
import uuid
from datetime import datetime
from typing import Callable, Optional, Tuple

log = logging.getLogger(__name__)
E164 = re.compile(r'^\+[1-9]\d{6,14}$')


class PhoneAuthError(Exception):
    def __init__(self, message: str, status: int = 401):
        super().__init__(message)
        self.status = status


def project_id() -> Optional[str]:
    return (os.getenv('FIREBASE_PROJECT_ID') or '').strip() or None


def web_config() -> Optional[dict]:
    """What the browser needs to start Firebase. Public by design (it ships in every page)."""
    pid, key = project_id(), (os.getenv('FIREBASE_API_KEY') or '').strip()
    if not pid or not key:
        return None
    return {'apiKey': key, 'projectId': pid,
            'authDomain': (os.getenv('FIREBASE_AUTH_DOMAIN') or f'{pid}.firebaseapp.com').strip(),
            'appId': (os.getenv('FIREBASE_APP_ID') or '').strip() or None}


def _verify_with_google(token: str, audience: str) -> dict:
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token
    # A minute of leeway: this computer's clock may be a second or two off Google's
    return id_token.verify_firebase_token(token, google_requests.Request(), audience=audience, clock_skew_in_seconds=60)


# Tests swap this for a fake (in-process only; the running server always asks Google)
verifier: Callable[[str, str], dict] = _verify_with_google


def check_token(token) -> dict:
    """Firebase's verified claims for this ID token, or PhoneAuthError."""
    pid = project_id()
    if not pid:
        raise PhoneAuthError('Phone sign-in is not set up on this server', 503)
    if not isinstance(token, str) or not token or len(token) > 4096:
        raise PhoneAuthError('No phone sign-in token received', 400)
    try:
        claims = verifier(token, pid)
    except ValueError as e:  # bad signature, expired, wrong audience...
        log.info('Rejected a Firebase token: %s', e)
        raise PhoneAuthError('Phone sign-in could not be verified. Please try again.')
    if not claims:
        raise PhoneAuthError('Phone sign-in could not be verified. Please try again.')
    if claims.get('aud') != pid:
        raise PhoneAuthError('That sign-in was made for a different app')
    if claims.get('iss') != f'https://securetoken.google.com/{pid}':
        raise PhoneAuthError('That sign-in did not come from our Firebase project')
    if not claims.get('sub'):
        raise PhoneAuthError('Firebase did not say who you are')
    phone = claims.get('phone_number')
    if not isinstance(phone, str) or not E164.match(phone):
        raise PhoneAuthError('That sign-in has no verified phone number', 403)
    return claims


def _clean_name(value, field: str) -> str:
    if value is None:
        return ''
    if not isinstance(value, str):
        raise PhoneAuthError(f'{field} must be text', 400)
    value = ' '.join(value.split())
    if len(value) > 60:
        raise PhoneAuthError(f'{field} must be at most 60 characters', 400)
    return value


def sign_in(service, claims: dict, first_name=None, last_name=None) -> Tuple[Optional[dict], bool]:
    """
    The account for these claims. Returns (user node as dict, created?), or (None, False) when
    the number is new and no first name was given yet: the caller asks for one.
    """
    sub, phone = claims['sub'], claims['phone_number']
    first, last = _clean_name(first_name, 'First name'), _clean_name(last_name, 'Last name')
    now = datetime.utcnow().isoformat()
    with service.driver.session(database=service.database) as s:
        found = s.run("MATCH (u:User {phoneSub: $sub}) RETURN u", sub=sub).single()
        if found:
            return dict(found['u']), False
        found = s.run("MATCH (u:User {phone: $phone}) RETURN u LIMIT 1", phone=phone).single()
        if found:
            user = dict(found['u'])
            if user.get('phoneSub') and user['phoneSub'] != sub:
                raise PhoneAuthError('This phone number is linked to a different sign-in', 409)
            # Firebase has verified this number, so it is safe to link it to the existing account
            s.run("""MATCH (u:User {id: $id}) SET u.phoneSub = $sub, u.phoneVerified = true,
                     u.phoneLinkedAt = $now""", id=user['id'], sub=sub, now=now).consume()
            user.update(phoneSub=sub, phoneVerified=True)
            return user, False
        if not first:
            return None, False  # new here: ask for a name, then come back with the same token
        user_id = str(uuid.uuid4())
        rec = s.run("""CREATE (u:User {id: $id, phone: $phone, phoneSub: $sub,
                                       firstName: $first, lastName: $last, birthday: null,
                                       emailVerified: false, phoneVerified: true, createdAt: $now,
                                       signUpMethod: 'phone'})
                       RETURN u""", id=user_id, phone=phone, sub=sub, first=first, last=last, now=now).single()
        user = dict(rec['u'])

    _claim_or_create_profile(service, user, phone)
    return user, True


def link(service, user_id: str, claims: dict) -> dict:
    """Add this verified phone number to a signed-in account."""
    sub, phone = claims['sub'], claims['phone_number']
    with service.driver.session(database=service.database) as s:
        other = s.run("""MATCH (u:User) WHERE (u.phoneSub = $sub OR u.phone = $phone) AND u.id <> $id
                         RETURN u.id AS id LIMIT 1""", sub=sub, phone=phone, id=user_id).single()
        if other:  # the same person may have two accounts: the caller can offer to join them
            err = PhoneAuthError('This mobile number already has its own FamilyTree account', 409)
            err.other_id = other['id']
            raise err
        rec = s.run("""MATCH (u:User {id: $id})
                       SET u.phone = $phone, u.phoneSub = $sub, u.phoneVerified = true,
                           u.phoneLinkedAt = $now
                       RETURN u""", id=user_id, phone=phone, sub=sub,
                    now=datetime.utcnow().isoformat()).single()
    if not rec:
        raise PhoneAuthError('Account not found', 404)
    return dict(rec['u'])


def _phone_key(value) -> str:
    """Digits only, without leading zeros (a local 0 prefix)."""
    return re.sub(r'\D', '', str(value or '')).lstrip('0')


def same_phone(recorded, verified) -> bool:
    """Is the number family recorded on a profile this verified number? The full number, or one
    typed without the country code."""
    have, want = _phone_key(recorded), _phone_key(verified)
    return bool(have and want and len(have) >= 8
                and (have == want or (want.endswith(have) and len(want) - len(have) <= 3)))


def _claim_or_create_profile(service, user: dict, phone: str):
    with service.driver.session(database=service.database) as s:
        rows = s.run("""MATCH (p:Person) WHERE p.claimedBy IS NULL AND p.misc IS NOT NULL
                          AND p.misc CONTAINS 'phone'
                        RETURN p.id AS id, p.misc AS misc""").data()
    for r in rows:
        try:
            misc = json.loads(r['misc'] or '{}')
        except ValueError:
            continue
        if same_phone(misc.get('phone'), phone):
            misc['phoneVerified'] = True
            service.update_person(r['id'], {'claimedBy': user['id'], 'misc': misc})
            return
    service.create_person({'firstName': user['firstName'], 'lastName': user.get('lastName') or '',
                           'birthday': '', 'claimedBy': user['id'],
                           'misc': {'phone': phone, 'phoneVerified': True}}, user['id'])
