import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Joining a Google account and a phone account that belong to the same person
(rules: services/account_merge.py). Runs the API in this process, with Google's and
Firebase's token checks replaced by stand-ins, so no real sign-in is needed:
    python tests/test_account_merge.py
"""
import json
import os

from people_helpers import PeopleTest

from app import create_app  # noqa: E402
from services import google_auth, phone_auth  # noqa: E402


def fake_google(token):
    _, sub, email = token.split('|')
    return {'sub': sub, 'email': email, 'given_name': 'Gita'}


def fake_phone(token):
    _, sub, number = token.split('|')
    return {'sub': sub, 'phone_number': number}


google_auth.check_token = fake_google
phone_auth.check_token = fake_phone
client = create_app().test_client()


class InProcess(PeopleTest):
    def _require_backend(self):
        pass

    def call(self, method, path, user=None, body=None, raw_body=None):
        r = client.open('/api' + path, method=method, json=body if method != 'GET' else None,
                        headers=testenv.auth_header(user))
        return r.status_code, r.get_json(silent=True)


t = InProcess('Account merge')
try:
    tag = t.tag
    g_user, p_user = t.make_user('Gita'), t.make_user('GitaPhone')
    t.db("MATCH (u:User {id: $u}) SET u.googleSub = $s", u=g_user, s=f'g-{tag}')
    t.db("MATCH (u:User {id: $u}) REMOVE u.email SET u.phoneSub = $s, u.phone = $n, u.phoneVerified = true",
         u=p_user, s=f'p-{tag}', n='+15550001234')
    P = {}
    P['Gita'] = t.make_person(g_user, 'Gita')['id']
    P['Dad'] = t.make_person(g_user, 'Dad')['id']
    P['GitaByPhone'] = t.make_person(p_user, 'Gita', birthday='1990-05-01')['id']
    P['Friend'] = t.make_person(p_user, 'Friend')['id']
    t.claim(P['Gita'], g_user)
    t.claim(P['GitaByPhone'], p_user)
    s, link = t.call('POST', '/relationships', g_user, {'type': 'parent', 'fromPersonId': P['Dad'], 'toPersonId': P['Gita']})
    t.db("""MATCH ()-[r:PARENT_OF]->(:Person {id: $c}) SET r.vouchedBy = coalesce(r.vouchedBy, []) + [$g, $p]""",
         c=P['Gita'], g=g_user, p=p_user)
    t.db("""MATCH (u:User {id: $u}) CREATE (u)-[:SAID]->(:AssistantMessage {id: $m, userId: $u, role: 'user',
            text: 'hello', lastName: $tag})""", u=p_user, m=f'msg-{tag}', tag=tag)

    phone_token = f'phone|p-{tag}|+15550001234'
    s, b = t.call('POST', '/auth/phone/link', g_user, {'idToken': phone_token})
    t.check('adding a number that has its own account offers to join them (409, canMerge)',
            s == 409 and b.get('canMerge') and b['other']['profile'] == f'Gita {tag}' and b['other']['peopleAdded'] == 2, (s, b))
    t.check('nothing changed before agreeing', len(t.db("MATCH (u:User {id: $u}) RETURN u", u=p_user)) == 1)

    s, b = t.call('POST', '/auth/phone/link', g_user, {'idToken': phone_token, 'merge': True})
    t.check('joining succeeds and keeps the signed-in account',
            s == 200 and b['merged'] and b['user']['id'] == g_user and b['user'].get('token'), (s, b))
    t.check('the phone account is gone', not t.db("MATCH (u:User {id: $u}) RETURN u", u=p_user))
    me = t.db("MATCH (u:User {id: $u}) RETURN u", u=g_user)[0]['u']
    t.check('both sign-ins are on the account now',
            me.get('googleSub') == f'g-{tag}' and me.get('phoneSub') == f'p-{tag}' and me.get('phone') == '+15550001234', me)
    claimed = t.db("MATCH (p:Person {claimedBy: $u}) RETURN p.id AS id, p.birthday AS b", u=g_user)
    t.check('the two profiles became one, keeping the one in the family and filling in its birthday',
            len(claimed) == 1 and claimed[0]['id'] == P['Gita'] and claimed[0]['b'] == '1990-05-01', claimed)
    t.check('the duplicate profile is gone', not t.db("MATCH (p:Person {id: $p}) RETURN p", p=P['GitaByPhone']))
    t.check('people the phone account added are now this account\'s',
            t.db("MATCH (p:Person {id: $p}) RETURN p.createdBy AS c", p=P['Friend'])[0]['c'] == g_user)
    v = t.db("MATCH ()-[r:PARENT_OF]->(:Person {id: $c}) RETURN r.vouchedBy AS v", c=P['Gita'])[0]['v']
    t.check('a link both accounts vouched for counts this person once', v.count(g_user) == 1 and p_user not in v, v)
    msg = t.db("MATCH (u:User)-[:SAID]->(m:AssistantMessage {id: $m}) RETURN u.id AS u, m.userId AS mu", m=f'msg-{tag}')
    t.check('the "Ask or tell" conversation moved over', msg and msg[0]['u'] == g_user and msg[0]['mu'] == g_user, msg)
    left = t.db("""MATCH (n) WHERE any(k IN [k IN keys(n) WHERE k <> 'mergedAccounts'] WHERE (valueType(n[k]) STARTS WITH 'STRING' AND n[k] CONTAINS $old)
              OR (valueType(n[k]) STARTS WITH 'LIST<STRING' AND any(x IN n[k] WHERE x CONTAINS $old)))
            RETURN count(n) AS n""", old=p_user)
    t.check('nothing names the old account any more', left[0]['n'] == 0, left)

    s, b = t.call('POST', '/auth/phone', None, {'idToken': phone_token})
    t.check('signing in with the number opens the joined account', s == 200 and b['user']['id'] == g_user, (s, b))
    s, b = t.call('POST', '/auth/google', None, {'credential': f'google|g-{tag}|gita.{tag}@example.test'})
    t.check('signing in with Google opens it too', s == 200 and b['user']['id'] == g_user, (s, b))
    s, b = t.call('GET', f"/persons/{P['Friend']}", g_user)
    t.check('the joined account sees the people the phone account added', s == 200, (s, b))

    # An admin account always stays, whichever one is signed in
    admin, phone2 = t.make_user('Admin'), t.make_user('AdminPhone')
    t.db("MATCH (u:User {id: $u}) SET u.googleSub = $s, u.email = $e", u=admin, s=f'ga-{tag}', e=f'admin.{tag}@example.test')
    t.db("MATCH (u:User {id: $u}) REMOVE u.email SET u.phoneSub = $s, u.phone = '+15550009999'", u=phone2, s=f'pa-{tag}')
    os.environ['ADMIN_USER_IDS'] = admin
    s, b = t.call('POST', '/auth/google/link', phone2,
                  {'credential': f'google|ga-{tag}|admin.{tag}@example.test', 'merge': True})
    t.check('joining into an admin keeps the admin account, signed in as it',
            s == 200 and b['user']['id'] == admin and not t.db("MATCH (u:User {id: $u}) RETURN u", u=phone2), (s, b))
    os.environ['ADMIN_USER_IDS'] = ''

    # Two different Google accounts are never joined
    a, c = t.make_user('One'), t.make_user('Two')
    t.db("MATCH (u:User {id: $u}) SET u.googleSub = $s", u=a, s=f'g1-{tag}')
    t.db("MATCH (u:User {id: $u}) SET u.googleSub = $s", u=c, s=f'g2-{tag}')
    s, b = t.call('POST', '/auth/google/link', a, {'credential': f'google|g2-{tag}|two.{tag}@example.test', 'merge': True})
    t.check('two accounts with different Google sign-ins are not joined (409)',
            s == 409 and len(t.db("MATCH (u:User) WHERE u.id IN [$a, $c] RETURN u", a=a, c=c)) == 2, (s, b))
finally:
    t.db("MATCH (m:AssistantMessage) WHERE m.lastName = $t DETACH DELETE m", t=t.tag)
    t.finish()
