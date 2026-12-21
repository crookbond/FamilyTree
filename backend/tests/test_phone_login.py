import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Sign in with a phone number (rules: services/phone_auth.py).

Runs the app in-process with Firebase's token check replaced by a fake, so no texts are sent.
Allowed: a new number is asked for a name, then gets an account and a profile; the same
number signs in to the same account; a number family recorded on a profile claims it;
an account that already has the number gets it linked; a signed-in account can link a phone,
and a phone account can link Google, so either opens the same account.
Refused: missing, odd, forged, expired or foreign tokens; tokens without a phone number;
bad names; a number or Google account that already belongs to someone else; not set up.
"""
import logging
import os
import sys

from neo4j import GraphDatabase

os.environ['FIREBASE_PROJECT_ID'] = 'test-family-project'
os.environ['FIREBASE_API_KEY'] = 'test-public-web-key'
os.environ['GOOGLE_CLIENT_ID'] = 'test-client.apps.googleusercontent.com'
from app import create_app  # noqa: E402
from services import phone_auth, google_auth  # noqa: E402

logging.disable(logging.CRITICAL)
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

PID = os.environ['FIREBASE_PROJECT_ID']
NUM = '+15555550'  # numbers reserved for fiction
TAG = 'Ptest'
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
    base = {'iss': f'https://securetoken.google.com/{PID}', 'aud': PID, 'sub': 'fb-sub-1',
            'phone_number': NUM + '101', 'firebase': {'sign_in_provider': 'phone'}}
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


def main():
    client = create_app().test_client()
    driver = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD),
                                  notifications_min_severity='OFF')
    db = testenv.DATABASE
    fake = {'claims': claims(), 'google': {}}

    def fake_verifier(token, audience):
        if token == 'bad-signature':
            raise ValueError('Could not verify token signature.')
        return dict(fake['claims'])

    phone_auth.verifier = fake_verifier
    google_auth.verifier = lambda cred, aud: dict(fake['google'])

    def sign_in(token='token', body=None, **over):
        fake['claims'] = claims(**over)
        return client.post('/api/auth/phone', json={'idToken': token, **(body or {})})

    def run(q, **p):
        with driver.session(database=db) as s:
            return s.run(q, **p).data()

    def cleanup():
        run("""MATCH (u:User) WHERE u.phone STARTS WITH $n OR u.lastName = $t OR u.email ENDS WITH '@ptest.example.test'
               OPTIONAL MATCH (p:Person {claimedBy: u.id}) DETACH DELETE p, u""", n=NUM, t=TAG)
        run("MATCH (p:Person) WHERE p.lastName = $t DETACH DELETE p", t=TAG)

    cleanup()
    try:
        print('\n=== Phone sign-in: allowed ===')
        r = client.get('/api/auth/config')
        fb = (r.get_json() or {}).get('firebase') or {}
        check('the page is told the Firebase web settings', fb.get('projectId') == PID and fb.get('apiKey'), r.get_json())

        r = sign_in()
        body = r.get_json()
        check('a new number is asked for a name first', r.status_code == 200 and body.get('needName') is True
              and body.get('phone') == NUM + '101', body)
        check('...and no account is made yet', not run("MATCH (u:User {phone: $p}) RETURN u.id AS id", p=NUM + '101'))

        r = sign_in(body={'firstName': '  Asha  ', 'lastName': TAG})
        body = r.get_json()
        user = (body or {}).get('user') or {}
        check('with a name, a new account is made', r.status_code == 200 and body.get('created') is True, body)
        check('it gets the app sign-in token', bool(user.get('token')), user)
        check('the name is tidied', user.get('firstName') == 'Asha', user.get('firstName'))
        check('the phone is saved and verified', user.get('phone') == NUM + '101' and user.get('phoneVerified') is True, user)
        check('an account with no email loads fine', user.get('email') == '', user.get('email'))
        prof = run("MATCH (p:Person {claimedBy: $u}) RETURN p.firstName AS f, p.misc AS m", u=user.get('id'))
        check('a profile is made for the new account', len(prof) == 1 and prof[0]['f'] == 'Asha', prof)
        no_pw = run("MATCH (u:User {id: $u}) RETURN u.passwordHash AS h", u=user.get('id'))
        check('no password is stored', no_pw and no_pw[0]['h'] is None, no_pw)

        r = sign_in()
        again = r.get_json()
        check('the same number signs in to the same account', r.status_code == 200 and again.get('created') is False
              and again['user']['id'] == user['id'], again)
        r = client.get('/api/persons', headers={'Authorization': 'Bearer ' + again['user']['token']})
        check('the token it gets works on the API', r.status_code == 200, r.status_code)

        # family recorded this number on a profile, without the country code
        run("CREATE (:Person {id: randomUUID(), firstName: 'Ravi', lastName: $t, misc: $m, isPrivate: false})",
            t=TAG, m='{"phone": "0555-555-0202"}')
        r = sign_in(sub='fb-sub-2', phone_number=NUM + '202', body={'firstName': 'Ravi', 'lastName': TAG})
        ravi = (r.get_json() or {}).get('user') or {}
        claimed = run("MATCH (p:Person {claimedBy: $u}) RETURN p.firstName AS f", u=ravi.get('id'))
        check('a new account claims the profile family recorded with that number', claimed == [{'f': 'Ravi'}], claimed)
        check('...rather than making a second profile',
              len(run("MATCH (p:Person) WHERE p.lastName = $t AND p.firstName = 'Ravi' RETURN p", t=TAG)) == 1)

        # an account that already has this number (e.g. from the old form) gets it linked
        run("""CREATE (:User {id: 'ptest-old', email: 'old@ptest.example.test', phone: $p, firstName: 'Old',
                              lastName: $t, phoneVerified: false})""", p=NUM + '303', t=TAG)
        r = sign_in(sub='fb-sub-3', phone_number=NUM + '303')
        b = r.get_json()
        check('an account with this number gets phone sign-in linked', r.status_code == 200
              and b['user']['id'] == 'ptest-old' and b['user']['phoneVerified'] is True, b)

        # a Google account links a phone, then the phone opens the same account
        run("""CREATE (:User {id: 'ptest-google', email: 'g@ptest.example.test', googleSub: 'g-ptest',
                              firstName: 'Gee', lastName: $t, emailVerified: true})""", t=TAG)
        g_auth = testenv.auth_header('ptest-google')
        fake['claims'] = claims(sub='fb-sub-4', phone_number=NUM + '404')
        r = client.post('/api/auth/phone/link', json={'idToken': 'token'}, headers=g_auth)
        check('a signed-in account can link a phone number', r.status_code == 200
              and r.get_json()['user']['phone'] == NUM + '404', r.get_json())
        r = sign_in(sub='fb-sub-4', phone_number=NUM + '404')
        check('...and then that phone signs in to the same account', r.get_json().get('user', {}).get('id') == 'ptest-google',
              r.get_json())

        # a phone account links Google, then Google opens the same account
        fake['google'] = {'iss': 'https://accounts.google.com', 'aud': os.environ['GOOGLE_CLIENT_ID'],
                          'sub': 'g-asha', 'email': 'asha@ptest.example.test', 'email_verified': True}
        r = client.post('/api/auth/google/link', json={'credential': 'token'}, headers=testenv.auth_header(user['id']))
        check('a phone account can link Google', r.status_code == 200
              and r.get_json()['user']['email'] == 'asha@ptest.example.test', r.get_json())
        r = client.post('/api/auth/google', json={'credential': 'token'})
        check('...and then Google signs in to the same account', r.get_json().get('user', {}).get('id') == user['id'],
              r.get_json())

        print('\n=== Phone sign-in: refused ===')
        refused = [
            ('no token', lambda: client.post('/api/auth/phone', json={}), 400),
            ('a token that is not text', lambda: client.post('/api/auth/phone', json={'idToken': 123}), 400),
            ('a huge token', lambda: client.post('/api/auth/phone', json={'idToken': 'x' * 5000}), 400),
            ('a forged or expired token', lambda: sign_in('bad-signature'), 401),
            ('a token for another Firebase project', lambda: sign_in(aud='someone-else'), 401),
            ('a token from another issuer', lambda: sign_in(iss='https://evil.example.test/x'), 401),
            ('a token that says no one', lambda: sign_in(sub=None), 401),
            ('a token with no phone number (e.g. email sign-in)', lambda: sign_in(sub='fb-x', phone_number=None), 403),
            ('a phone number that is not a number', lambda: sign_in(sub='fb-x', phone_number='12345'), 403),
            ('a name over 60 characters', lambda: sign_in(sub='fb-new', phone_number=NUM + '505',
                                                          body={'firstName': 'x' * 61}), 400),
            ('a name that is not text', lambda: sign_in(sub='fb-new', phone_number=NUM + '505',
                                                        body={'firstName': ['Asha']}), 400),
            ('a number already linked to a different sign-in', lambda: sign_in(sub='fb-other', phone_number=NUM + '101'), 409),
        ]
        for name, call, want in refused:
            r = call()
            check(f'refused: {name} ({want})', r.status_code == want, (r.status_code, r.get_json()))
        check('refused attempts made no accounts', not run("MATCH (u:User {phone: $p}) RETURN u", p=NUM + '505'))

        fake['claims'] = claims(sub='fb-sub-1', phone_number=NUM + '101')
        r = client.post('/api/auth/phone/link', json={'idToken': 'token'}, headers=g_auth)
        check("refused: linking someone else's number (409)", r.status_code == 409, r.get_json())
        r = client.post('/api/auth/phone/link', json={'idToken': 'token'})
        check('refused: linking without being signed in (401)', r.status_code == 401, r.status_code)
        r = client.post('/api/auth/google/link', json={'credential': 'token'}, headers=g_auth)
        check("refused: linking a Google account that belongs to someone else (409)", r.status_code == 409, r.get_json())

        saved = os.environ.pop('FIREBASE_PROJECT_ID')
        try:
            r = sign_in()
            check('refused: phone sign-in when the server has no Firebase project (503)', r.status_code == 503, r.status_code)
            check('...and the page is told phone sign-in is off', client.get('/api/auth/config').get_json().get('firebase') is None)
        finally:
            os.environ['FIREBASE_PROJECT_ID'] = saved

        phone_auth.verifier = phone_auth._verify_with_google
        r = client.post('/api/auth/phone', json={'idToken': 'not.a.real.jwt'})
        check("refused by Google's real check: a garbage token (401)", r.status_code == 401, (r.status_code, r.get_json()))
    finally:
        cleanup()
        driver.close()
    print(f'\nPhone sign-in: {passed}/{passed + len(failures)} passed')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
