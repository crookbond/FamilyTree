import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Querying people: reading one person, listing, search with privacy, editing details,
and every relationship query on a known three-generation family.
Needs the test backend: python app.py --test

The family used (names below are first names; all share the run's tag as last name):

    Grandpa + Grandma
      ├── Dad + Mom ─────────────── Me + Wife ── Son ── Grandkid
      │    │                          ├── Sis ── Niece
      │    └── (Dad + Ex, former) ─── HalfBro
      └── Aunt + Uncle ─── Cousin
    Wife also has StepKid (with WifeEx)
"""
from people_helpers import PeopleTest

t = PeopleTest('Querying people')
try:
    me_user = t.make_user('Me')
    other_user = t.make_user('Other')

    P = {}
    for name, gender in [('Grandpa', 'male'), ('Grandma', 'female'), ('Dad', 'male'), ('Mom', 'female'),
                         ('Ex', 'female'), ('Aunt', 'female'), ('Uncle', 'male'), ('Me', 'male'),
                         ('Wife', 'female'), ('WifeEx', 'male'), ('Sis', 'female'), ('HalfBro', 'male'),
                         ('Cousin', 'male'), ('Niece', 'female'), ('Son', 'male'), ('Grandkid', 'female'),
                         ('StepKid', 'male')]:
        P[name] = t.make_person(me_user, name, gender=gender)['id']
    t.claim(P['Me'], me_user)

    def parent(par, child):
        status, body = t.call('POST', '/relationships', me_user,
                              {'type': 'parent', 'fromPersonId': P[par], 'toPersonId': P[child]})
        assert status == 201, (par, child, body)

    def married(a, b, status='current'):
        s, body = t.call('POST', '/relationships', me_user,
                         {'type': 'spouse', 'fromPersonId': P[a], 'toPersonId': P[b], 'status': status})
        assert s == 201, (a, b, body)

    for par, kids in {'Grandpa': ['Dad', 'Aunt'], 'Grandma': ['Dad', 'Aunt'], 'Dad': ['Me', 'Sis', 'HalfBro'],
                      'Mom': ['Me', 'Sis'], 'Ex': ['HalfBro'], 'Aunt': ['Cousin'], 'Uncle': ['Cousin'],
                      'Sis': ['Niece'], 'Me': ['Son'], 'Wife': ['Son', 'StepKid'], 'WifeEx': ['StepKid'],
                      'Son': ['Grandkid']}.items():
        for kid in kids:
            parent(par, kid)
    married('Grandpa', 'Grandma'); married('Dad', 'Mom'); married('Dad', 'Ex', 'previous')
    married('Aunt', 'Uncle'); married('Me', 'Wife')

    name_of = {v: k for k, v in P.items()}
    names = lambda ids: sorted(name_of.get(i, i) for i in ids)

    # --- reading one person --------------------------------------------------
    status, me = t.get(P['Me'], me_user)
    t.check('read a person by id', status == 200 and me['firstName'] == 'Me', (status, me))
    t.check('person shows both parents', {me['parent1'], me['parent2']} == {P['Dad'], P['Mom']}, me)
    t.check('person shows children', names(me['children']) == ['Son'], names(me['children']))
    t.check('person shows spouse with status', me['spouse'] == [{'id': P['Wife'], 'status': 'current'}], me['spouse'])
    t.check('person shows a verification for each direct link',
            sorted(l['kind'] for l in me['links']) == ['child', 'parent', 'parent', 'spouse'], me['links'])

    status, body = t.get('no-such-person', me_user)
    t.check('unknown id returns 404', status == 404, (status, body))
    status, body = t.call('GET', f"/persons/{P['Me']}")
    t.check('reading requires being signed in (401)', status == 401, status)
    status, body = t.get(P['Me'], 'not-a-real-user')
    t.check('an unknown user id is refused (401)', status == 401, status)

    # --- listing and search ------------------------------------------------
    status, everyone = t.call('GET', '/persons', me_user)
    mine = [p for p in everyone if p['lastName'] == t.tag]
    t.check('list includes every person we added', status == 200 and len(mine) == len(P), len(mine))
    status, found = t.call('GET', '/persons/search', me_user)
    t.check('search returns our people', status == 200 and len([p for p in found if p['lastName'] == t.tag]) == len(P))

    # --- editing details ---------------------------------------------------
    status, upd = t.call('PUT', f"/persons/{P['Me']}", me_user, {'location': 'Mumbai', 'bio': 'Engineer'})
    t.check('update changes the given fields', status == 200 and upd['location'] == 'Mumbai'
            and upd['bio'] == 'Engineer', upd)
    t.check('update leaves other fields and links alone', upd['firstName'] == 'Me'
            and {upd['parent1'], upd['parent2']} == {P['Dad'], P['Mom']} and upd['spouse'] == me['spouse'], upd)
    status, body = t.call('PUT', '/persons/no-such-person', me_user, {'bio': 'x'})
    t.check('updating an unknown id returns 404', status == 404, (status, body))
    status, body = t.call('PUT', f"/persons/{P['Me']}", me_user, {'claimedBy': other_user})
    t.check('update cannot hand a profile to another account', t.get(P['Me'], me_user)[1]['claimedBy'] == me_user,
            (status, body))
    t.claim(P['Me'], me_user)  # undo, in case the check above failed, so later checks stay independent

    # claiming and editing someone else's profile (claiming takes an invite: test_invites.py)
    newbie = t.make_user('Newbie')
    status, body = t.call('PUT', f"/persons/{P['Cousin']}", newbie, {'claimedBy': newbie})
    t.check('nobody can claim a profile by editing it (403)', status == 403
            and t.get(P['Cousin'], me_user)[1].get('claimedBy') is None, (status, body))
    t.claim(P['Cousin'], newbie)
    status, body = t.call('PUT', f"/persons/{P['Cousin']}", me_user, {'claimedBy': me_user})
    t.check("nobody can take over a claimed profile (403)", status == 403, (status, body))
    status, body = t.call('PUT', f"/persons/{P['Cousin']}", me_user, {'bio': 'written by someone else'})
    t.check("others cannot change a claimed profile's details (403)", status == 403, (status, body))
    status, body = t.call('PUT', f"/persons/{P['Cousin']}", me_user, {'spouse': [P['StepKid']]})
    t.check("others can still add links to a claimed profile (they wait for its owner)", status == 200
            and any(l['personId'] == P['StepKid'] and l['verification'] == 'pending' for l in body['links']), body)
    t.call('PUT', f"/persons/{P['Cousin']}", newbie, {'spouse': []})
    status, body = t.call('PUT', f"/persons/{P['Me']}", me_user, {'firstName': '  '})
    t.check('a first name cannot be blanked out (400)', status == 400, (status, body))

    # --- privacy -------------------------------------------------------------
    status, body = t.call('POST', f"/persons/{P['Me']}/toggle-privacy", other_user)
    t.check("someone else cannot make my profile private (403)", status == 403, (status, body))
    t.db("MATCH (p:Person {id: $id}) SET p.isPrivate = false", id=P['Me'])  # reset in case it was changed
    status, body = t.call('POST', f"/persons/{P['Me']}/toggle-privacy", me_user)
    t.check('owner makes their profile private', status == 200 and body['person']['isPrivate'] is True, body)
    status, found = t.call('GET', '/persons/search', other_user)
    t.check('private profile is hidden from other people\'s search', all(p['id'] != P['Me'] for p in found))
    status, found = t.call('GET', '/persons/search', me_user)
    t.check('owner still finds their private profile', any(p['id'] == P['Me'] for p in found))
    status, body = t.get(P['Me'], other_user)
    t.check('private profile reads as not found for others', status == 404, status)
    status, body = t.get(P['Me'], me_user)
    t.check('owner can read their private profile', status == 200, status)
    t.call('POST', f"/persons/{P['Me']}/toggle-privacy", me_user)
    status, body = t.get(P['Me'], other_user)
    t.check('making it public again shows it to others', status == 200, status)

    # --- relationship queries ------------------------------------------------
    def rel(path, key=None):
        status, body = t.call('GET', f"/persons/{P['Me']}/{path}", me_user)
        assert status == 200, (path, status, body)
        return body if key is None else body[key]

    p = rel('parents')
    t.check('parents', names([p['parent1'], p['parent2']]) == ['Dad', 'Mom'], p)
    t.check('children', names(rel('children', 'children')) == ['Son'])
    t.check('siblings (both parents shared)', names(rel('siblings', 'siblings')) == ['Sis'])
    t.check('half-siblings (one parent shared)', names(rel('half-siblings', 'halfSiblings')) == ['HalfBro'])
    t.check("step-parents (a parent's spouse who isn't my parent)", names(rel('step-parents', 'stepParents')) == ['Ex'])
    t.check("step-children (my spouse's children who aren't mine)",
            names(rel('step-children', 'stepChildren')) == ['StepKid'])
    t.check('spouses', rel('spouses', 'spouses') == [{'id': P['Wife'], 'status': 'current'}])
    t.check('grandparents (ancestors depth 1)', names(rel('ancestors?depth=1', 'ancestors')) == ['Grandma', 'Grandpa'])
    t.check('grandchildren (descendants depth 1)', names(rel('descendants?depth=1', 'descendants')) == ['Grandkid'])
    u = rel('uncles')
    t.check('aunts and uncles by blood', names(u['uncles']) == ['Aunt'], names(u['uncles']))
    t.check('aunts and uncles by marriage', names(u['byMarriage']) == ['Uncle'], names(u['byMarriage']))
    t.check('uncles filter: men only', names(rel('uncles?relationship=1', 'byMarriage')) == ['Uncle']
            and rel('uncles?relationship=1', 'uncles') == [])
    t.check('cousins', names(rel('cousins', 'cousins')) == ['Cousin'])
    t.check('nieces and nephews', names(rel('nieces-nephews', 'niecesNephews')) == ['Niece'])

    status, sis_view = t.call('GET', f"/persons/{P['HalfBro']}/step-parents", me_user)
    t.check("Mom is HalfBro's step-parent", names(sis_view['stepParents']) == ['Mom'], sis_view)
    status, body = t.call('GET', '/persons/no-such-person/siblings', me_user)
    t.check('relationship query on an unknown id returns 404', status == 404, (status, body))
    status, body = t.call('GET', f"/persons/{P['Me']}/ancestors?depth=0", me_user)
    t.check('ancestors with depth 0 is refused (400)', status == 400, (status, body))
finally:
    t.finish()
