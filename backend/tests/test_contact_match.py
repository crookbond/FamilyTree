import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
"Is this you?" when a relative records someone's phone number or email on a profile
(rules: services/contact_match.py). Runs the API in this process:
    python tests/test_contact_match.py
"""
import random

from people_helpers import PeopleTest

from app import create_app  # noqa: E402

client = create_app().test_client()


class InProcess(PeopleTest):
    def _require_backend(self):
        pass

    def call(self, method, path, user=None, body=None, raw_body=None):
        r = client.open('/api' + path, method=method, json=body if method != 'GET' else None,
                        headers=testenv.auth_header(user))
        return r.status_code, r.get_json(silent=True)


t = InProcess('Is this you?')
users = []
try:
    tag = t.tag
    num = f'+1555{random.randint(1000000, 9999999)}'
    local = num[2:]  # as family might type it, without the country code
    num2 = f'+1556{random.randint(1000000, 9999999)}'

    ramesh, vimal, stranger, wendy = (t.make_user(n) for n in ('Ramesh', 'VimalAcct', 'Stranger', 'Wendy'))
    users += [ramesh, vimal, stranger, wendy]
    t.db("MATCH (u:User {id: $u}) REMOVE u.email SET u.phone = $n, u.phoneVerified = true", u=vimal, n=num)
    t.db("MATCH (u:User {id: $u}) SET u.email = $e, u.googleSub = $s, u.emailVerified = true",
         u=wendy, e=f'wendy.{tag}@example.test', s=f'g-w-{tag}')
    t.db("MATCH (u:User {id: $u}) REMOVE u.email SET u.phone = $n, u.phoneVerified = true", u=stranger, n=num2)

    P = {}
    P['Ramesh'] = t.make_person(ramesh, 'Ramesh')['id']
    t.claim(P['Ramesh'], ramesh)
    P['Vimal'] = t.make_person(ramesh, 'Vimal', parent1=P['Ramesh'])['id']
    P['VimalOwn'] = t.make_person(vimal, 'Vimal')['id']
    t.claim(P['VimalOwn'], vimal)
    P['Kid'] = t.make_person(vimal, 'Kid', parent1=P['VimalOwn'])['id']

    s, b = t.call('PUT', f"/persons/{P['Vimal']}", ramesh, {'misc': {'phone': local}})
    t.check('a relative can record a phone number on a profile', s == 200, (s, b))
    t.check('who recorded it is remembered',
            t.db("MATCH (p:Person {id: $p}) RETURN p.contactAddedBy AS by", p=P['Vimal'])[0]['by'] == ramesh)

    s, b = t.call('GET', '/contact-matches', vimal)
    qs = (b or {}).get('questions', [])
    t.check('the number\'s owner is asked once, naming the relative and the profile',
            s == 200 and len(qs) == 1 and qs[0]['personName'] == f'Vimal {tag}'
            and qs[0]['addedBy'] == f'Ramesh {tag}' and qs[0]['via'] == 'phone' and qs[0]['willMerge'], (s, b))
    s, b2 = t.call('GET', '/contact-matches', vimal)
    t.check('asking again does not repeat the question', len(b2['questions']) == 1, b2)
    t.check('nothing is merged or claimed before they answer',
            t.db("MATCH (p:Person {id: $p}) RETURN p.claimedBy AS c", p=P['Vimal'])[0]['c'] is None)
    s, _ = t.call('GET', f"/persons/{P['Ramesh']}", vimal)
    t.check('before answering they still cannot see that family', s == 404, s)

    s, b = t.call('GET', '/contact-matches', stranger)
    t.check('someone with a different number is not asked', s == 200 and b['questions'] == [], b)
    s, b = t.call('POST', f"/contact-matches/{qs[0]['id']}", stranger, {'yes': True})
    t.check('nobody else can answer for them (404)', s == 404, (s, b))
    s, b = t.call('POST', f"/contact-matches/{qs[0]['id']}", vimal, {'yes': 'sure'})
    t.check('the answer must be yes or no (400)', s == 400, (s, b))

    s, b = t.call('POST', f"/contact-matches/{qs[0]['id']}", vimal, {'yes': True})
    t.check('"yes, that\'s me" makes them that person, merging their own profile into it',
            s == 200 and b.get('merged') and b.get('personId') in (P['Vimal'], P['VimalOwn']), (s, b))
    kept = b['personId']
    mine = t.db("MATCH (p:Person {claimedBy: $u}) RETURN p.id AS id", u=vimal)
    t.check('one profile is left, and it is theirs', [m['id'] for m in mine] == [kept], mine)
    t.check('it sits in the family that added them',
            t.db("MATCH (:Person {id: $r})-[:PARENT_OF]->(v:Person {id: $v}) RETURN v", r=P['Ramesh'], v=kept))
    t.check('the people they added came along',
            t.db("MATCH (:Person {id: $v})-[:PARENT_OF]->(k:Person {id: $k}) RETURN k", v=kept, k=P['Kid']))
    s, _ = t.call('GET', f"/persons/{P['Ramesh']}", vimal)
    t.check('now they see the family that added them', s == 200, s)
    s, b = t.call('POST', f"/contact-matches/{qs[0]['id']}", vimal, {'yes': True})
    t.check('it cannot be answered twice (409)', s == 409, (s, b))

    # "No, not me": nothing changes; whoever recorded it is told, without whose it is
    P['Wrong'] = t.make_person(ramesh, 'Wrongly')['id']
    t.call('PUT', f"/persons/{P['Wrong']}", ramesh, {'misc': {'email': f'Wendy.{tag}@Example.test'}})
    s, b = t.call('GET', '/contact-matches', wendy)
    qs = b.get('questions', [])
    t.check('an email address that matches a Google account is asked about too',
            len(qs) == 1 and qs[0]['via'] == 'email' and not qs[0]['willMerge'], b)
    s, b = t.call('POST', f"/contact-matches/{qs[0]['id']}", wendy, {'yes': False})
    t.check('"no, not me" is accepted', s == 200 and b.get('declined'), (s, b))
    t.check('and changes nothing',
            t.db("MATCH (p:Person {id: $p}) RETURN p.claimedBy AS c", p=P['Wrong'])[0]['c'] is None)
    s, b = t.call('GET', '/contact-matches', wendy)
    t.check('a "no" is remembered: not asked again', b['questions'] == [], b)
    s, b = t.call('GET', '/contact-matches', ramesh)
    notes = b.get('notes', [])
    t.check('the relative who recorded it is told it is not that person\'s',
            len(notes) == 1 and notes[0]['personName'] == f'Wrongly {tag}' and 'Wendy' not in str(notes), b)
    s, _ = t.call('POST', f"/contact-matches/{notes[0]['id']}/seen", ramesh)
    s2, b = t.call('GET', '/contact-matches', ramesh)
    t.check('once read, the note goes away', s == 200 and b['notes'] == [], b)
    s, _ = t.call('POST', f"/contact-matches/{notes[0]['id']}/seen", wendy)
    t.check('only that relative can dismiss it (404)', s == 404, s)

    # The number was taken off again before the answer
    P['Gone'] = t.make_person(ramesh, 'Maybe')['id']
    t.call('PUT', f"/persons/{P['Gone']}", ramesh, {'misc': {'phone': num2}})
    s, b = t.call('GET', '/contact-matches', stranger)
    q = b['questions'][0]
    t.call('PUT', f"/persons/{P['Gone']}", ramesh, {'misc': {}})
    s, b = t.call('POST', f"/contact-matches/{q['id']}", stranger, {'yes': True})
    t.check('if the number was removed meanwhile, "yes" does nothing (410)',
            s == 410 and t.db("MATCH (p:Person {id: $p}) RETURN p.claimedBy AS c", p=P['Gone'])[0]['c'] is None, (s, b))

    # People who have died are never asked about
    P['Late'] = t.make_person(ramesh, 'Late', deceased=True)['id']
    t.call('PUT', f"/persons/{P['Late']}", ramesh, {'misc': {'phone': num2}})
    s, b = t.call('GET', '/contact-matches', stranger)
    t.check('a profile marked deceased is not asked about', b['questions'] == [], b)
finally:
    if users:
        t.db("MATCH (c:ContactMatch) WHERE c.userId IN $u OR c.addedBy IN $u DETACH DELETE c", u=users)
    t.finish()
