import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Each signed-in person sees only their own family (rules: services/visibility.py).
Needs the test backend: python app.py --test

    Family A: AnnDad -> Ann (claimed by ann_user)        Family B: BobMom -> Bob (claimed by bob_user)
    Loner: added by ann_user, not linked to anyone (still Ann's: she added them)
"""
from people_helpers import PeopleTest

t = PeopleTest('Visibility')
try:
    ann_user, bob_user, nobody = t.make_user('Ann'), t.make_user('Bob'), t.make_user('Newcomer')
    P = {}
    for name, user in [('AnnDad', ann_user), ('Ann', ann_user), ('Loner', ann_user),
                       ('BobMom', bob_user), ('Bob', bob_user)]:
        P[name] = t.make_person(user, name)['id']
    t.claim(P['Ann'], ann_user)
    t.claim(P['Bob'], bob_user)
    t.call('POST', '/relationships', ann_user, {'type': 'parent', 'fromPersonId': P['AnnDad'], 'toPersonId': P['Ann']})
    t.call('POST', '/relationships', bob_user, {'type': 'parent', 'fromPersonId': P['BobMom'], 'toPersonId': P['Bob']})

    def ids(path, user):
        s, b = t.call('GET', path, user)
        return s, {p['id'] for p in b} if s == 200 else b

    for path in ('/persons', '/persons/search'):
        s, seen = ids(path, ann_user)
        t.check(f'{path}: Ann sees her family and the person she added',
                s == 200 and {P['Ann'], P['AnnDad'], P['Loner']} <= seen, seen)
        t.check(f"{path}: Ann does not see Bob's family", s == 200 and not seen & {P['Bob'], P['BobMom']}, seen)
        s, seen = ids(path, nobody)
        t.check(f'{path}: someone with no family yet sees no one from these families',
                s == 200 and not seen & set(P.values()), seen)

    s, b = t.call('GET', f"/persons/{P['BobMom']}", ann_user)
    t.check("another family's profile is not found (404)", s == 404, (s, b))
    s, b = t.call('GET', f"/persons/{P['Bob']}/tree", ann_user)
    t.check("another family's tree is not found (404)", s == 404, (s, b))
    s, b = t.call('GET', f"/persons/{P['Bob']}/parents", ann_user)
    t.check("another family's relatives are not found (404)", s == 404, (s, b))
    s, b = t.call('PUT', f"/persons/{P['BobMom']}", ann_user, {'firstName': 'Changed'})
    t.check("another family's profile cannot be changed (404)", s == 404, (s, b))
    s, b = t.call('POST', '/relationships', ann_user, {'type': 'parent', 'fromPersonId': P['Ann'], 'toPersonId': P['Bob']})
    t.check('nobody can link themselves into another family (404)', s == 404, (s, b))

    s, b = t.call('GET', f"/persons/{P['AnnDad']}", ann_user)
    t.check('her own family still opens', s == 200 and b['id'] == P['AnnDad'], (s, b))
    s, b = t.call('GET', f"/persons/{P['Ann']}/parents", ann_user)
    t.check("her own family's relatives still load", s == 200 and P["AnnDad"] in (b.get("parent1"), b.get("parent2")), (s, b))

    # Once the families are joined (a marriage), each sees the other
    t.db("""MATCH (a:Person {id: $a}), (b:Person {id: $b})
            CREATE (a)-[:SPOUSE_OF {id: randomUUID(), status: 'current'}]->(b)""", a=P['Ann'], b=P['Bob'])
    import time
    time.sleep(0.2)
    t.call('PUT', f"/persons/{P['Ann']}", ann_user, {'notes': 'married'})  # any change clears the cache
    s, seen = ids('/persons', ann_user)
    t.check('after a marriage joins the families, Ann sees Bob\'s side', s == 200 and P['BobMom'] in seen, seen)
finally:
    t.finish()
