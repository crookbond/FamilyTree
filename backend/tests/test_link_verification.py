import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""End-to-end test of link verification (confirm, reject, competing parents, merges).
Needs the test backend: python app.py --test. Cleans up after itself."""
import json, sys, uuid, urllib.request, urllib.error
from neo4j import GraphDatabase
from config.config import Config

BASE = testenv.API_URL
TAG = 'zzverify' + uuid.uuid4().hex[:6]
drv = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD))
results = []


def call(method, path, user=None, body=None):
    url = BASE + path
    if user and method in ('GET', 'DELETE'):
        url += ('&' if '?' in url else '?') + 'userId=' + user
    data = None
    if method in ('POST', 'PUT'):
        data = json.dumps({**(body or {}), **({'userId': user} if user else {})}).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={'Content-Type': 'application/json', **testenv.auth_header(user)})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b'null')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'null')


def check(name, cond, detail=''):
    results.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  -> {detail}'))


def person(first, user=None, birthday=''):
    st, p = call('POST', '/persons', user, {'firstName': first, 'lastName': TAG, 'birthday': birthday})
    assert st == 201, p
    return p['id']


def link_of(pid, kind, other, user):
    st, p = call('GET', f'/persons/{pid}', user)
    return next((l for l in p['links'] if l['kind'] == kind and l['personId'] == other), None)


def rel(user, typ, a, b, **extra):
    return call('POST', '/relationships', user, {'type': typ, 'fromPersonId': a, 'toPersonId': b, **extra})


try:
    with drv.session(database=testenv.DATABASE) as s:
        users = {}
        for n in ['kid', 'dad', 'cousin', 'outsider']:
            uid = str(uuid.uuid4()); users[n] = uid
            s.run("CREATE (:User {id: $id, email: $e, firstName: $n, lastName: $t, birthday: '', emailVerified: true})",
                  id=uid, e=f'{n}@{TAG}.test', n=n, t=TAG).consume()
    K, D, C, O = users['kid'], users['dad'], users['cousin'], users['outsider']

    grandpa = person('Grandpa', K, '1920-01-01')
    dad = person('Dad', K); kid = person('Kid', K); uncle = person('Uncle', K); cousin = person('Cousin', K)
    with drv.session(database=testenv.DATABASE) as s:
        for pid, uid in [(kid, K), (dad, D), (cousin, C)]:
            s.run("MATCH (p:Person {id: $p}) SET p.claimedBy = $u", p=pid, u=uid).consume()

    # 1-2: a link to someone with an account waits for them
    st, r = rel(K, 'parent', dad, kid)
    check('parent link created', st == 201 and r['state'] == 'linked', r)
    l = link_of(kid, 'parent', dad, K)
    check('link to an account holder is pending', l['verification'] == 'pending', l)
    st, r = call('POST', f"/links/{l['id']}/confirm", D)
    check('confirmed once the other person agrees', r.get('verification') == 'confirmed', r)

    # 3: ancestors with no account need two descendants
    rel(K, 'parent', grandpa, dad); rel(K, 'parent', grandpa, uncle); rel(K, 'parent', uncle, cousin)
    gu = link_of(uncle, 'parent', grandpa, K)
    check('ancestor link starts unverified', gu['verification'] == 'unverified' and gu['vouches'] == 1, gu)
    st, r = call('POST', f"/links/{gu['id']}/confirm", O)
    check('an outsider vouching does not count', r.get('verification') == 'unverified', r)
    st, r = call('POST', f"/links/{gu['id']}/confirm", C)
    check('second descendant confirms it', r.get('verification') == 'confirmed' and r['qualifyingVouches'] == 2, r)

    # 4: a cited source satisfies an end with no account
    gd = link_of(dad, 'parent', grandpa, K)
    call('POST', f"/links/{gd['id']}/confirm", D)
    st, r = call('GET', f"/links/{gd['id']}", D)
    check('grandpa-dad: two descendants vouched (kid, dad)', r['verification'] == 'confirmed', r)
    st, r = call('POST', f"/links/{gu['id']}/cite", C, {'citation': '1950 census'})
    check('citation recorded', r.get('cited') and r['citation'] == '1950 census', r)

    # 5: competing parent never overwrites
    stranger = person('Stranger', O)
    st, r = rel(O, 'parent', stranger, kid, parentSlot=1)
    check('second father becomes competing', st == 201 and r['state'] == 'competing', r)
    st, p = call('GET', f'/persons/{kid}', K)
    check('kid still has Dad in slot 1', p['parent1'] == dad, p['parent1'])
    st, r = call('POST', f"/links/{r['id']}/resolve", O, {'keep': 'proposed'})
    check('outsider cannot resolve', st == 400, r)
    rv = call('GET', '/links/review', K)[1]
    check('kid sees competing parent in review', any(x['from']['id'] == stranger for x in rv['competing']), rv['competing'])
    prop_id = next(x['id'] for x in rv['competing'] if x['from']['id'] == stranger)
    st, r = call('POST', f'/links/{prop_id}/resolve', K, {'keep': 'current'})
    check('kid keeps Dad; stranger link disputed', r.get('state') == 'disputed', r)

    stranger2 = person('Stranger2', O)
    st, r = rel(O, 'parent', stranger2, kid, parentSlot=1)
    st, r = call('POST', f"/links/{r['id']}/resolve", K, {'keep': 'proposed'})
    st, p = call('GET', f'/persons/{kid}', K)
    check('choosing proposed swaps the parent', p['parent1'] == stranger2, p['parent1'])
    dad_link = link_of(kid, 'parent', dad, K)
    check('old parent left the tree', dad_link is None, dad_link)
    dl = call('GET', '/links/review', K)[1]['disputed']
    dad_disp = next(x for x in dl if x['from']['id'] == dad)
    st, r = call('POST', f"/links/{dad_disp['id']}/restore", K)
    check('restoring into a full slot makes it compete', r.get('state') == 'competing', r)
    st, r = call('POST', f"/links/{dad_disp['id']}/resolve", K, {'keep': 'proposed'})
    st, p = call('GET', f'/persons/{kid}', K)
    check('Dad back in slot 1', p['parent1'] == dad and stranger2 not in (p['parent1'], p['parent2']), p)

    # 6: reject vs flag
    mom = person('Mom', O)
    st, r = rel(O, 'spouse', dad, mom)
    sp = link_of(dad, 'spouse', mom, D)
    check('spouse link pending for Dad', sp['verification'] == 'pending', sp)
    st, r = call('POST', f"/links/{sp['id']}/reject", D, {'note': 'not my wife'})
    check('Dad rejects: disputed', r.get('state') == 'disputed', r)
    st, p = call('GET', f'/persons/{dad}', D)
    check('disputed spouse not in spouse list', all(x['id'] != mom for x in p['spouse']), p['spouse'])
    st, r = call('POST', f"/links/{gu['id']}/reject", O, {'note': 'doubt it'})
    check('outsider reject only flags', r.get('state') == 'active' and r['flags'] == 1, r)

    # 7: delete rules
    junk = person('Junk', O)
    st, r = rel(O, 'parent', junk, stranger)
    jl = link_of(stranger, 'parent', junk, O)
    st, r = call('DELETE', f"/relationships/{jl['id']}", O)
    check('creator can delete an unvouched link', st == 200, r)
    st, r = call('DELETE', f"/relationships/{gu['id']}", O)
    check('outsider cannot delete a vouched link', st == 403, r)

    # 8: review inbox
    rv = call('GET', '/links/review', D)[1]
    check('Dad review lists nothing unanswered for Dad-Kid', all(x['to']['id'] != kid for x in rv['toAnswer']), rv['toAnswer'])
    check('review hides other users ids', 'vouchedBy' not in json.dumps(rv), '')

    # 9: merge suggestions
    grandpa_dup = person('Grandpa', O, '1920-01-01')
    other_child = person('Aunt', O)
    rel(O, 'parent', grandpa_dup, other_child)
    sug = call('GET', f'/persons/{kid}/merge-suggestions', K)[1]
    g = next((x for x in sug if {x['keep']['id'], x['duplicate']['id']} == {grandpa, grandpa_dup}), None)
    check('duplicate grandpa suggested', g and 'same birthday (1920-01-01)' in g['reasons'], sug)
    st, r = call('POST', '/merges', K, {'keepId': grandpa, 'duplicateId': grandpa_dup})
    check('approved merge moves links', st == 200 and r['linksMoved'] == 1, r)
    st, p = call('GET', f'/persons/{other_child}', K)
    check('aunt now child of the kept grandpa', grandpa in (p['parent1'], p['parent2']), p)
    twin = person('Kid', O)
    rel(O, 'parent', dad, twin)
    sug = call('GET', f'/persons/{kid}/merge-suggestions', K)[1]
    t = next((x for x in sug if twin in (x['keep']['id'], x['duplicate']['id'])), None)
    check('same-name sibling suggested, claimed kept', t and t['keep']['id'] == kid and t['keep']['isYou'], sug)
    call('POST', '/merges/dismiss', K, {'keepId': kid, 'duplicateId': twin})
    sug = call('GET', f'/persons/{kid}/merge-suggestions', K)[1]
    check('dismissed pair not suggested again', all(twin not in (x['keep']['id'], x['duplicate']['id']) for x in sug), sug)
    st, r = call('POST', '/merges', O, {'keepId': twin, 'duplicateId': kid})
    check('outsider cannot merge into a claimed profile', st == 400, r)

    # 10: third parent through PUT is competing, not an error or overwrite
    st, p = call('PUT', f'/persons/{kid}', O, {'parent2': stranger})
    st, p2 = call('GET', f'/persons/{kid}', K)
    check('PUT parent2 on empty slot links', p2['parent2'] == stranger, p2['parent2'])
    st, p = call('PUT', f'/persons/{kid}', O, {'parent1': junk})
    st, p2 = call('GET', f'/persons/{kid}', K)
    check('PUT over a filled slot does not overwrite', p2['parent1'] == dad, p2['parent1'])
finally:
    with drv.session(database=testenv.DATABASE) as s:
        n = s.run("MATCH (p:Person {lastName: $t}) DETACH DELETE p RETURN count(p) AS n", t=TAG).single()['n']
        u = s.run("MATCH (u:User {lastName: $t}) DETACH DELETE u RETURN count(u) AS n", t=TAG).single()['n']
        print(f'cleanup: {n} people, {u} users removed')
    drv.close()
passed = sum(ok for _, ok in results)
print(f"\n{passed}/{len(results)} passed")
sys.exit(0 if passed == len(results) else 1)
