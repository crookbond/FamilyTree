import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Sign in with Google (rules: services/google_auth.py).

Google's ID tokens can't be minted in a test, so this runs the real Flask routes in-process and
swaps only Google's signature check for a fake that returns chosen claims (or fails like a bad
signature). Every rule after that check runs for real, against the test database.

  allowed  a new Google user gets an account and a profile; signing in again gives the same
           account; an existing email+password account gets Google linked (email in any case)
           and its password still works; a new user claims the profile family made for their email
  refused  no client id on the server; no, odd or huge token; a token Google's check rejects;
           made for another app; not from Google; no user id; unverified or missing email; an
           email already linked to another Google account; password login to a Google-only account
  Google only (as on the real site, PASSWORD_LOGIN off)
           password login and register are refused; linking Google to an old password account
           deletes its password hash, so no password is kept and that password stops working
"""
import logging
import os
import sys

from neo4j import GraphDatabase

os.environ['GOOGLE_CLIENT_ID'] = 'test-client.apps.googleusercontent.com'
from app import create_app  # noqa: E402
from services import google_auth  # noqa: E402
from config.config import Config  # noqa: E402

logging.disable(logging.CRITICAL)  # the app logs every request at DEBUG
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

CID = os.environ['GOOGLE_CLIENT_ID']
DOMAIN = '@gtest.example.test'
failures, passed = [], 0


def check(name, ok, detail=''):
    global passed
    if ok:
        passed += 1
        print(f'  PASS  {name}')
    else:
        failures.append(f'{name}: {detail}')
        print(f'  FAIL  {name}\n        {detail}')


def claims(**over):
    base = {'iss': 'https://accounts.google.com', 'aud': CID, 'sub': 'g-sub-1', 'email': 'Meera.G' + DOMAIN,
            'email_verified': True, 'given_name': 'Meera', 'family_name': 'Gtest'}
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


def main():
    client = create_app().test_client()
    driver = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD),
                                  notifications_min_severity='OFF')
    db = testenv.DATABASE
    fake = {'claims': claims()}

    def fake_verifier(credential, audience):
        if credential == 'bad-signature':
            raise ValueError('Could not verify token signature.')
        return dict(fake['claims'])

    google_auth.verifier = fake_verifier

    def sign_in(credential='token', **over):
        fake['claims'] = claims(**over)
        return client.post('/api/auth/google', json={'credential': credential})

    def cleanup():
        with driver.session(database=db) as s:
            s.run("""MATCH (u:User) WHERE u.email ENDS WITH $d
                     OPTIONAL MATCH (p:Person {claimedBy: u.id}) DETACH DELETE p, u""", d=DOMAIN.lower()).consume()
            s.run("MATCH (u:User) WHERE toLower(u.email) ENDS WITH $d DETACH DELETE u", d=DOMAIN.lower()).consume()
            s.run("MATCH (p:Person) WHERE p.lastName = 'Gtest' DETACH DELETE p").consume()

    cleanup()
    try:
        print('Allowed')
        r = client.get('/api/auth/config')
        check('the page is told the client id', r.get_json().get('googleClientId') == CID, r.get_json())

        r = sign_in()
        body = r.get_json()
        check('a new Google user gets an account', r.status_code == 200 and body['created'] is True, body)
        user = body.get('user', {})
        check('with their name and email (lower case)', user.get('firstName') == 'Meera'
              and user.get('email') == ('meera.g' + DOMAIN), user)
        token = user.get('token')
        r = client.get('/api/persons/me/tree?up=0&down=0', headers={'Authorization': f'Bearer {token}'})
        root = (r.get_json() or {}).get('people', [{}])[0]
        check('the returned token works, and they have their own profile',
              r.status_code == 200 and root.get('isMe') and root.get('firstName') == 'Meera', r.get_json())
        r2 = sign_in()
        check('signing in again gives the same account', r2.status_code == 200 and r2.get_json()['created'] is False
              and r2.get_json()['user']['id'] == user.get('id'), r2.get_json())
        r3 = sign_in(email='MEERA.G' + DOMAIN.upper())
        check('Google\'s own id decides, even if the email\'s case changes', r3.get_json()['user']['id'] == user.get('id'))

        pw_email = 'ravi.pw' + DOMAIN
        r = client.post('/api/auth/register', json={'email': pw_email, 'password': 'Correct-horse-1',
                                                      'firstName': 'Ravi', 'lastName': 'Gtest', 'birthday': '1980-01-01'})
        check('(setup) an email+password account exists', r.status_code == 201, r.get_json())
        pw_id = r.get_json().get('id')
        r = sign_in(sub='g-sub-ravi', email='Ravi.PW' + DOMAIN, given_name='Ravi')
        check('Google is linked to an existing account with that email',
              r.status_code == 200 and r.get_json()['created'] is False and r.get_json()['user']['id'] == pw_id, r.get_json())
        r = client.post('/api/auth/login', json={'email': pw_email, 'password': 'Correct-horse-1'})
        check('and its password still works', r.status_code == 200, r.status_code)

        with driver.session(database=db) as s:
            s.run("""CREATE (:Person {id: 'gtest-waiting', firstName: 'Asha', lastName: 'Gtest', birthday: '1950-02-02',
                     misc: '{"email": "asha.g@gtest.example.test"}', createdAt: '2026-01-01'})""").consume()
        r = sign_in(sub='g-sub-asha', email='Asha.G' + DOMAIN, given_name='Asha')
        with driver.session(database=db) as s:
            owner = s.run("MATCH (p:Person {id: 'gtest-waiting'}) RETURN p.claimedBy AS o").single()['o']
        check('a new user claims the profile family made for their email',
              r.status_code == 200 and owner == r.get_json()['user']['id'], owner)

        print('Refused')
        refused = [
            ('no token', lambda: client.post('/api/auth/google', json={}), 400),
            ('a token that is not text', lambda: client.post('/api/auth/google', json={'credential': 12345}), 400),
            ('a huge token', lambda: client.post('/api/auth/google', json={'credential': 'x' * 5000}), 400),
            ('a token Google\'s check rejects (forged or expired)', lambda: sign_in('bad-signature'), 401),
            ('a token made for another app', lambda: sign_in(aud='someone-else.apps.googleusercontent.com'), 401),
            ('a token not issued by Google', lambda: sign_in(iss='https://evil.example.com'), 401),
            ('a token without a Google user id', lambda: sign_in(sub=''), 401),
            ('an unverified email', lambda: sign_in(sub='g-sub-new', email='new.g' + DOMAIN, email_verified=False), 403),
            ('no email at all', lambda: sign_in(sub='g-sub-new2', email=None), 403),
            ('an email already linked to a different Google account', lambda: sign_in(sub='g-sub-other'), 409),
            ('password login to a Google-only account', lambda: client.post(
                '/api/auth/login', json={'email': 'meera.g' + DOMAIN, 'password': ''}), 401),
            ('password login to a Google-only account with any password', lambda: client.post(
                '/api/auth/login', json={'email': 'meera.g' + DOMAIN, 'password': 'guess'}), 401),
        ]
        for label, call, want in refused:
            r = call()
            check(f'refused: {label}', r.status_code == want, f'{r.status_code} {r.get_json()}')
        with driver.session(database=db) as s:
            n = s.run("MATCH (u:User) WHERE u.email IN $e RETURN count(u) AS n",
                      e=['new.g' + DOMAIN]).single()['n']
        check('a refused sign-in creates no account', n == 0, n)

        google_auth.verifier = google_auth._verify_with_google
        r = client.post('/api/auth/google', json={'credential': 'not.a.real.jwt'})
        check('refused: a garbage token, with Google\'s real check', r.status_code == 401, r.get_json())
        saved = os.environ.pop('GOOGLE_CLIENT_ID')
        r = client.post('/api/auth/google', json={'credential': 'anything'})
        os.environ['GOOGLE_CLIENT_ID'] = saved
        check('refused: the server has no Google client id', r.status_code == 503, r.status_code)
        saved = os.environ.pop('GOOGLE_CLIENT_ID')
        r = client.get('/api/auth/config')
        os.environ['GOOGLE_CLIENT_ID'] = saved
        check('and then the page is told Google is off', r.get_json().get('googleClientId') is None)

        print('Google only (as on the real site)')
        google_auth.verifier = fake_verifier
        old_email = 'old.pw' + DOMAIN
        r = client.post('/api/auth/register', json={'email': old_email, 'password': 'Old-password-9',
                                                      'firstName': 'Old', 'lastName': 'Gtest', 'birthday': '1970-01-01'})
        check('(setup) an account from before, with a password', r.status_code == 201, r.get_json())
        old_id = r.get_json().get('id')
        Config.PASSWORD_LOGIN = False
        try:
            cfg = client.get('/api/auth/config').get_json()
            check('the page is told there is no password sign-in', cfg.get('passwordLogin') is False, cfg)
            r = client.post('/api/auth/login', json={'email': old_email, 'password': 'Old-password-9'})
            check('refused: password login, even with the right password', r.status_code == 403
                  and r.get_json().get('useGoogle') is True, f'{r.status_code} {r.get_json()}')
            r = client.post('/api/auth/register', json={'email': 'brand.new' + DOMAIN, 'password': 'Whatever-1',
                                                          'firstName': 'New', 'lastName': 'Gtest', 'birthday': '1990-01-01'})
            check('refused: registering with a password', r.status_code == 403, f'{r.status_code} {r.get_json()}')
            with driver.session(database=db) as s:
                n = s.run("MATCH (u:User {email: $e}) RETURN count(u) AS n", e='brand.new' + DOMAIN).single()['n']
            check('and no account was made', n == 0, n)
            r = sign_in(sub='g-sub-old', email=old_email, given_name='Old')
            check('Google signs in to the old account', r.status_code == 200
                  and r.get_json()['user']['id'] == old_id, r.get_json())
            with driver.session(database=db) as s:
                h = s.run("MATCH (u:User {id: $id}) RETURN u.passwordHash AS h", id=old_id).single()['h']
            check('and its password hash is deleted', h is None, 'a hash is still stored')
        finally:
            Config.PASSWORD_LOGIN = True
        r = client.post('/api/auth/login', json={'email': old_email, 'password': 'Old-password-9'})
        check('the old password no longer works anywhere', r.status_code == 401, r.status_code)
        r = sign_in(sub='g-sub-old', email=old_email, given_name='Old')
        check('Google still does', r.status_code == 200 and r.get_json()['user']['id'] == old_id, r.get_json())
        r = sign_in(sub='g-sub-ravi', email='Ravi.PW' + DOMAIN, given_name='Ravi')
        with driver.session(database=db) as s:
            h = s.run("MATCH (u:User {id: $id}) RETURN u.passwordHash AS h", id=pw_id).single()['h']
        check('(test server, password login on) linking keeps the test account\'s password', h is not None)
    finally:
        cleanup()
        driver.close()
    print(f'\nGoogle sign-in: {passed}/{passed + len(failures)} passed')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
