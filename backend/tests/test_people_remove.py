import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Removing people: the person disappears everywhere, their links go with them, relatives
are left intact and correct, and only the right people may delete.
Needs the test backend: python app.py --test
"""
from people_helpers import PeopleTest

t = PeopleTest('Removing people')
try:
    me = t.make_user('Remover')
    other = t.make_user('Other')

    def family():
        """Grandpa -> Dad (married to Mom) -> Kid1, Kid2 ; Kid1 -> Baby. Returns name -> id."""
        f = {n: t.make_person(me, n)['id'] for n in ['Grandpa', 'Dad', 'Mom', 'Kid1', 'Kid2', 'Baby']}
        for par, kid in [('Grandpa', 'Dad'), ('Dad', 'Kid1'), ('Dad', 'Kid2'), ('Mom', 'Kid1'),
                         ('Mom', 'Kid2'), ('Kid1', 'Baby')]:
            s, b = t.call('POST', '/relationships', me,
                          {'type': 'parent', 'fromPersonId': f[par], 'toPersonId': f[kid]})
            assert s == 201, b
        s, b = t.call('POST', '/relationships', me,
                      {'type': 'spouse', 'fromPersonId': f['Dad'], 'toPersonId': f['Mom']})
        assert s == 201, b
        return f

    def delete(pid, user=me):
        return t.call('DELETE', f'/persons/{pid}', user)

    def edges_touching(pid):
        return t.db("MATCH (:Person {id: $id})-[r]-() RETURN count(r) AS n", id=pid)[0]['n']

    # --- a person with no relatives -------------------------------------------
    lone = t.make_person(me, 'Lone')['id']
    status, body = delete(lone)
    t.check('delete returns 200', status == 200, (status, body))
    t.check('deleted person can no longer be read (404)', t.get(lone, me)[0] == 404)
    status, everyone = t.call('GET', '/persons', me)
    t.check('deleted person is gone from the list', all(p['id'] != lone for p in everyone))
    t.check('deleted person is gone from the database',
            not t.db("MATCH (p:Person {id: $id}) RETURN p.id AS id", id=lone))
    status, body = delete(lone)
    t.check('deleting the same person twice returns 404', status == 404, (status, body))
    status, body = delete('no-such-person')
    t.check('deleting an unknown id returns 404', status == 404, (status, body))

    # --- a person in the middle of a family -----------------------------------
    f = family()
    status, body = delete(f['Dad'])
    t.check('delete a parent who has a spouse and children', status == 200, (status, body))
    t.check("no links are left pointing at the deleted person",
            not t.db("MATCH (p:Person {id: $id}) RETURN p", id=f['Dad']) and
            not t.db("MATCH ()-[r]-() WHERE r.id IS NOT NULL AND (startNode(r).id = $id OR endNode(r).id = $id) "
                     "RETURN r", id=f['Dad']))
    _, kid1 = t.get(f['Kid1'], me)
    t.check("children keep their other parent", [kid1['parent1'], kid1['parent2']].count(f['Mom']) == 1
            and f['Dad'] not in (kid1['parent1'], kid1['parent2']), kid1)
    t.check("children's links no longer list the deleted parent",
            all(l['personId'] != f['Dad'] for l in kid1['links']), kid1['links'])
    _, mom = t.get(f['Mom'], me)
    t.check('spouse no longer lists the deleted person', mom['spouse'] == [], mom['spouse'])
    t.check("spouse keeps their children", sorted(mom['children']) == sorted([f['Kid1'], f['Kid2']]), mom['children'])
    _, gp = t.get(f['Grandpa'], me)
    t.check("the deleted person's parent no longer lists them as a child", gp['children'] == [], gp['children'])
    _, sib = t.call('GET', f"/persons/{f['Kid1']}/siblings", me)
    t.check('siblings who still share a parent stay siblings', sib['siblings'] == [f['Kid2']], sib)
    _, anc = t.call('GET', f"/persons/{f['Baby']}/ancestors?depth=1", me)
    t.check("grandchild's grandparents no longer include the deleted person", anc['ancestors'] == [f['Mom']], anc)
    t.check('the other people in the family are untouched',
            all(t.get(f[n], me)[0] == 200 for n in ['Grandpa', 'Mom', 'Kid1', 'Kid2', 'Baby']))

    # --- links that are not in the tree go too --------------------------------
    f2 = family()
    rival = t.make_person(me, 'Rival')['id']
    s, b = t.call('POST', '/relationships', me, {'type': 'parent', 'fromPersonId': rival,
                                                'toPersonId': f2['Kid1'], 'parentSlot': 1})
    t.check('setup: rival parent is recorded as competing', b.get('state') == 'competing', b)
    delete(rival)
    t.check('deleting a competing parent removes the proposal', edges_touching(rival) == 0
            and not t.db("MATCH (:Person)-[r:PROPOSED_PARENT_OF]->(:Person {id: $k}) RETURN r", k=f2['Kid1']))
    _, kid = t.get(f2['Kid1'], me)
    t.check("the child's real parents are unchanged", {kid['parent1'], kid['parent2']} == {f2['Dad'], f2['Mom']}, kid)

    # --- who may delete ----------------------------------------------------------
    anon_target = t.make_person(me, 'AnonTarget')['id']
    status, body = t.call('DELETE', f'/persons/{anon_target}')
    t.check('deleting requires being signed in (401)', status == 401, (status, body))
    owned = t.make_person(me, 'Owned')['id']
    t.claim(owned, me)
    status, body = delete(owned, other)
    t.check("someone else cannot delete a profile that has an account (403)", status == 403, (status, body))
    t.check("...and the profile is still there", t.get(owned, me)[0] == 200)
    # people nobody has claimed: only whoever added them, while no one else relies on them
    theirs = t.make_person(other, 'AddedByOther')['id']
    status, body = delete(theirs, me)
    t.check("you cannot delete someone another account added (403)", status == 403, (status, body))
    status, body = delete(theirs, other)
    t.check("the account that added a person can delete them", status == 200, (status, body))
    shared = t.make_person(me, 'Shared')['id']
    kid = t.make_person(me, 'SharedKid')['id']
    s, b = t.call('POST', '/relationships', me, {'type': 'parent', 'fromPersonId': shared, 'toPersonId': kid})
    lid = b['id']
    t.call('POST', f'/links/{lid}/confirm', other)
    status, body = delete(shared, me)
    t.check("a person whose links others have vouched for cannot be deleted (403)", status == 403, (status, body))
    t.check("...and they are still there", t.get(shared, me)[0] == 200)
    t.call('POST', f'/links/{lid}/reject', other)
    status, body = delete(shared, me)
    t.check("once no one else vouches, the creator can delete them", status == 200, (status, body))
    t.check("deleting a profile never deletes the account itself",
            t.db("MATCH (u:User {id: $u}) RETURN u.id AS id", u=me) != [])
finally:
    t.finish()
