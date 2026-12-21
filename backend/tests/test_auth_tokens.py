import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Sign-in tokens: login and registration hand out a signed token, the API accepts only that
token as proof of who you are, and a userId in the request can no longer impersonate anyone.
Also covers claiming the profile registration matched by name and birthday.
Needs the test backend: python app.py --test
"""
from people_helpers import PeopleTest

t = PeopleTest('Sign-in tokens')
try:
    password = 'Test-pass-123!'

    def register(first, birthday='1990-01-01', email=None):
        return t.call('POST', '/auth/register', None, {
            'email': email or f'{first.lower()}.{t.tag}@example.test', 'password': password,
            'firstName': first, 'lastName': t.tag, 'birthday': birthday})

    def bearer(token):
        return {'Authorization': f'Bearer {token}'}

    # --- registration and login give a token ----------------------------------
    status, reg = register('Tok')
    t.check('registration returns a token', status == 201 and isinstance(reg.get('token'), str), (status, reg))
    status, login = t.call('POST', '/auth/login', None, {'email': f'tok.{t.tag}@example.test', 'password': password})
    tok_user = (login or {}).get('user') or {}
    token = tok_user.get('token')
    t.check('login returns the user with a token', status == 200 and token and tok_user.get('id') == reg.get('id'),
            (status, login))
    t.check('login response never includes the password hash', 'password' not in str(login).lower()
            or 'password_hash' not in str(login), login)
    status, body = t.call('POST', '/auth/login', None, {'email': f'tok.{t.tag}@example.test', 'password': 'wrong'})
    t.check('wrong password is refused (401) with no token', status == 401 and 'token' not in str(body), (status, body))

    # --- the token is what identifies you ------------------------------------
    status, body = t.call_raw('GET', '/persons', headers=bearer(token))
    t.check('a valid token reads data', status == 200, status)
    status, body = t.call_raw('GET', f"/persons?userId={reg['id']}")
    t.check('a bare userId without a token is refused (401)', status == 401, (status, body))
    status, body = t.call_raw('GET', '/persons', headers=bearer(token[:-4] + 'abcd'))
    t.check('a tampered token is refused (401)', status == 401, (status, body))
    status, body = t.call_raw('GET', '/persons', headers={'Authorization': 'Basic abc'})
    t.check('a non-Bearer header is refused (401)', status == 401, (status, body))
    status, body = t.call_raw('GET', '/persons', headers=bearer(testenv.token_for('no-such-user')))
    t.check('a token for an account that does not exist is refused (401)', status == 401, (status, body))

    victim = t.make_user('Victim')
    vp = t.make_person(victim, 'VictimProfile')['id']
    t.claim(vp, victim)
    status, body = t.call_raw('POST', f'/persons/{vp}/toggle-privacy', headers=bearer(token),
                              body={'userId': victim})
    t.check("a userId in the body cannot act as someone else (403, or 404 outside your family)", status in (403, 404), (status, body))
    status, body = t.call_raw('DELETE', f'/persons/{vp}?userId={victim}', headers=bearer(token))
    t.check("...nor delete their profile (403/404)", status in (403, 404) and t.get(vp, victim)[0] == 200, (status, body))
    # people the token holder may reach (their own family); the body still names the victim
    a = t.make_person(reg['id'], 'A')['id']
    b = t.make_person(reg['id'], 'B')['id']
    status, rel = t.call_raw('POST', '/relationships', headers=bearer(token),
                             body={'type': 'spouse', 'fromPersonId': a, 'toPersonId': b, 'userId': victim})
    added_by = t.db("MATCH (:Person {id: $a})-[r:SPOUSE_OF]-() RETURN r.createdBy AS c", a=a)
    t.check('links are credited to the token holder, not a userId in the body',
            status == 201 and added_by and added_by[0]['c'] == reg['id'], (status, added_by))

    for path, method in [('/relationships', 'POST'), (f'/persons/{vp}/toggle-privacy', 'POST'),
                         (f'/persons/{vp}/invite', 'POST'), ('/merge-duplicates/x', 'POST'), ('/parent-claims', 'POST'),
                         (f'/relationships/person/{vp}', 'GET'), (f'/persons/{vp}/disconnect-parent', 'POST')]:
        status, _ = t.call_raw(method, path, body={'userId': victim})
        t.check(f'{method} {path.split("/")[1]}/... needs sign-in (401)', status == 401, status)

finally:
    t.finish()
