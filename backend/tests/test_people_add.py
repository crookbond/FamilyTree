import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Adding people: creating a person with every field, with relatives in one request,
and the input the API must refuse. Needs the test backend: python app.py --test
"""
from people_helpers import PeopleTest

t = PeopleTest('Adding people')
try:
    me = t.make_user('Adder')

    # --- a person with every field -----------------------------------------
    status, p = t.call('POST', '/persons', me, {
        'firstName': 'Asha', 'lastName': t.tag, 'birthday': '1950-04-12', 'location': 'Pune',
        'gender': 'female', 'bio': 'Loves gardening', 'deathDate': '2020-01-01',
        'misc': {'nickname': 'Ash', 'phone': '+15550001111'},
    })
    t.check('create returns 201', status == 201, status)
    t.check('create returns a new id', isinstance(p.get('id'), str) and len(p['id']) > 10, p.get('id'))
    for field, want in [('firstName', 'Asha'), ('lastName', t.tag), ('birthday', '1950-04-12'),
                        ('location', 'Pune'), ('gender', 'female'), ('bio', 'Loves gardening'),
                        ('deathDate', '2020-01-01')]:
        t.check(f'create keeps {field}', p.get(field) == want, p.get(field))
    t.check('misc details are kept as an object', p.get('misc') == {'nickname': 'Ash', 'phone': '+15550001111'},
            p.get('misc'))
    t.check('new person is not claimed', p.get('claimedBy') is None, p.get('claimedBy'))
    t.check('new person is public', p.get('isPrivate') is False, p.get('isPrivate'))
    t.check('new person has no relatives', p.get('parent1') is None and p.get('parent2') is None
            and p.get('children') == [] and p.get('spouse') == [] and p.get('links') == [], p)

    status, again = t.get(p['id'], me)
    t.check('created person can be read back', status == 200 and again['firstName'] == 'Asha', (status, again))

    # --- minimal person ----------------------------------------------------
    status, m = t.call('POST', '/persons', me, {'firstName': 'Min', 'lastName': t.tag})
    t.check('only a name is required', status == 201, (status, m))
    t.check('missing birthday and location become empty text', m.get('birthday') == '' and m.get('location') == '', m)

    # --- each create makes a different person --------------------------------
    a = t.make_person(me, 'Twin', birthday='2000-01-01')
    b = t.make_person(me, 'Twin', birthday='2000-01-01')
    t.check('two people with the same details stay separate', a['id'] != b['id'])

    # --- names with non-English characters --------------------------------
    status, u = t.call('POST', '/persons', me, {'firstName': 'शांति', 'lastName': t.tag, 'location': 'Zürich'})
    t.check('unicode names are stored as typed', status == 201 and u.get('firstName') == 'शांति'
            and u.get('location') == 'Zürich', u)

    # --- clients cannot set internal fields --------------------------------
    status, s = t.call('POST', '/persons', me, {'firstName': 'Sneaky', 'lastName': t.tag,
                                                'id': 'my-own-id', 'parent9': 'x', 'role': 'admin'})
    t.check('client cannot choose the id', status == 201 and s.get('id') != 'my-own-id', s.get('id'))
    stored = t.db("MATCH (p:Person {id: $id}) RETURN keys(p) AS k", id=s['id'])[0]['k']
    t.check('unknown fields are not stored', 'role' not in stored and 'parent9' not in stored
            and 'userId' not in stored, stored)

    # --- adding with relatives in the same request --------------------------
    dad = t.make_person(me, 'Dad', gender='male')
    mom = t.make_person(me, 'Mom', gender='female')
    status, kid = t.call('POST', '/persons', me, {'firstName': 'Kid', 'lastName': t.tag,
                                                  'parent1': dad['id'], 'parent2': mom['id']})
    t.check('create with both parents', status == 201 and kid['parent1'] == dad['id']
            and kid['parent2'] == mom['id'], kid)
    status, d = t.get(dad['id'], me)
    t.check('parent sees the new child', kid['id'] in d['children'], d['children'])
    t.check('the new link records who added it', any(l['personId'] == kid['id'] and l['vouches'] == 1
                                                      for l in d['links']), d['links'])
    status, sp = t.call('POST', '/persons', me, {'firstName': 'Spouse', 'lastName': t.tag,
                                                 'spouse': [{'id': dad['id'], 'status': 'current'}]})
    t.check('create with a spouse', status == 201 and sp['spouse'] == [{'id': dad['id'], 'status': 'current'}],
            sp.get('spouse'))
    status, d = t.get(dad['id'], me)
    t.check('the spouse link shows on both people', {'id': sp['id'], 'status': 'current'} in d['spouse'], d['spouse'])

    # --- input that must be refused ------------------------------------------
    status, body = t.call('POST', '/persons', me, {'firstName': 'Orphan', 'lastName': t.tag,
                                                   'parent1': 'no-such-person'})
    t.check('unknown parent id is refused (400)', status == 400, (status, body))
    t.check('...and no half-made person is left behind',
            not t.db("MATCH (p:Person {firstName: 'Orphan', lastName: $t}) RETURN p.id AS id", t=t.tag), '')

    status, body = t.call('POST', '/persons', me, {'firstName': 'Self', 'lastName': t.tag,
                                                   'spouse': ['no-such-person']})
    t.check('unknown spouse id is refused (400)', status == 400, (status, body))

    status, body = t.call('POST', '/persons', me, raw_body=b'{not json')
    t.check('malformed JSON is refused (400)', status == 400, (status, body))

    status, body = t.call('POST', '/persons', me, {'lastName': t.tag})
    t.check('a person without a first name is refused (400)', status == 400, (status, body))

    status, body = t.call('POST', '/persons', me, {'firstName': '   ', 'lastName': t.tag})
    t.check('a blank first name is refused (400)', status == 400, (status, body))

    status, body = t.call('POST', '/persons', None, {'firstName': 'Anon', 'lastName': t.tag})
    t.check('adding a person requires being signed in (401)', status == 401, (status, body))
finally:
    t.finish()
