import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Invites: the only way to become someone who is already in the tree (rules: services/invites.py).
Needs the test backend: python app.py --test

    Dad + Mom (Mom added by Dad's account; neither claimed)
      ├── Me (claimed by me_user)
      └── Sis (unclaimed)
    Grandpa (Dad's father, deceased)
"""
from people_helpers import PeopleTest

t = PeopleTest('Invites')
try:
    me_user = t.make_user('Me')
    stranger = t.make_user('Stranger')
    P = {}
    for name, gender in [('Dad', 'male'), ('Mom', 'female'), ('Me', 'male'), ('Sis', 'female'), ('Grandpa', 'male')]:
        P[name] = t.make_person(me_user, name, gender=gender)['id']
    t.claim(P['Me'], me_user)
    t.db("MATCH (p:Person {id: $p}) SET p.deceased = true", p=P['Grandpa'])
    for parent in ('Dad', 'Mom'):
        for child in ('Me', 'Sis'):
            t.call('POST', '/relationships', me_user, {'type': 'parent', 'fromPersonId': P[parent], 'toPersonId': P[child]})
    t.call('POST', '/relationships', me_user, {'type': 'spouse', 'fromPersonId': P['Dad'], 'toPersonId': P['Mom']})
    t.call('POST', '/relationships', me_user, {'type': 'parent', 'fromPersonId': P['Grandpa'], 'toPersonId': P['Dad']})
    # Mom was added by someone else: me_user may still invite her, as her child
    t.db("MATCH (p:Person {id: $p}) SET p.createdBy = $u", p=P['Mom'], u=stranger)

    # --- who may invite -------------------------------------------------------------
    s, b = t.call('GET', f"/persons/{P['Sis']}/invite", me_user)
    t.check('whoever added a person may invite them', s == 200 and b['canInvite'], b)
    s, b = t.call('GET', f"/persons/{P['Mom']}/invite", me_user)
    t.check('a child may invite a parent someone else added', s == 200 and b['canInvite'], b)
    s, b = t.call('POST', f"/persons/{P['Sis']}/invite", stranger)
    t.check('someone unrelated who did not add them may not (403)', s == 403, (s, b))
    s, b = t.call('POST', f"/persons/{P['Grandpa']}/invite", me_user)
    t.check('nobody can be invited to be someone who has passed away (403)', s == 403, (s, b))
    s, b = t.call('POST', f"/persons/{P['Me']}/invite", me_user)
    t.check('a profile that already has an account cannot be invited (403)', s == 403, (s, b))

    # --- making and reusing a link ----------------------------------------------------
    s, inv = t.call('POST', f"/persons/{P['Sis']}/invite", me_user)
    t.check('an invite link is made', s == 200 and len(inv.get('token', '')) > 16, (s, inv))
    s, again = t.call('POST', f"/persons/{P['Sis']}/invite", me_user)
    t.check('asking again gives the same link', again.get('token') == inv.get('token'), again)
    s, info = t.call_raw('GET', f"/invites/{inv['token']}")
    t.check('anyone with the link sees who it is for and who sent it, without signing in',
            s == 200 and info['personName'].startswith('Sis') and info['invitedBy'].startswith('Me')
            and 'mode' not in info, (s, info))
    s, b = t.call_raw('GET', '/invites/not-a-real-token')
    t.check('a made-up link is refused (404)', s == 404, (s, b))

    # --- no other way to claim --------------------------------------------------------
    newbie = t.make_user('Newbie')
    s, b = t.call('PUT', f"/persons/{P['Sis']}", newbie, {'claimedBy': newbie})
    t.check('claiming by editing the profile is refused (403, or 404 outside your family)', s in (403, 404), (s, b))

    # --- accepting with no profile of your own: you simply become them ---------------------
    s, info = t.call('GET', f"/invites/{inv['token']}", newbie)
    t.check('signed in with no profile: the page says you will take the profile', info.get('mode') == 'claim', info)
    s, b = t.call('POST', f"/invites/{inv['token']}/accept", newbie)
    t.check('accepting claims the invited profile', s == 200 and b['personId'] == P['Sis'] and not b['merged'], (s, b))
    t.check('the profile now belongs to the new account', t.get(P['Sis'], me_user)[1]['claimedBy'] == newbie)
    s, b = t.call('POST', f"/invites/{inv['token']}/accept", stranger)
    t.check('a used link stops working (410)', s == 410, (s, b))

    # --- accepting after starting your own tree: your profile merges in -----------------
    s, inv2 = t.call('POST', f"/persons/{P['Mom']}/invite", me_user)
    mom_user = t.make_user('MomAccount')
    own = t.make_person(mom_user, 'Mommy', gender='female')['id']
    t.claim(own, mom_user)
    brother = t.make_person(mom_user, 'Uncle', gender='male')['id']
    t.call('POST', '/relationships', mom_user, {'type': 'sibling', 'fromPersonId': own, 'toPersonId': brother})
    grandma = t.make_person(mom_user, 'Nani', gender='female')['id']
    t.call('POST', '/relationships', mom_user, {'type': 'parent', 'fromPersonId': grandma, 'toPersonId': own})
    s, info = t.call('GET', f"/invites/{inv2['token']}", mom_user)
    t.check('signed in with your own tree: the page says your profile will be joined in',
            info.get('mode') == 'merge' and info['yourProfile']['id'] == own, info)
    s, b = t.call('POST', f"/invites/{inv2['token']}/accept", mom_user)
    t.check('accepting merges the two profiles', s == 200 and b['merged'], (s, b))
    kept = b.get('personId')
    rows = t.db("""MATCH (p:Person {id: $k}) OPTIONAL MATCH (par:Person)-[:PARENT_OF]->(p)
                   OPTIONAL MATCH (p)-[:PARENT_OF]->(c:Person) OPTIONAL MATCH (p)-[:SPOUSE_OF]-(sp:Person)
                   RETURN p.claimedBy AS owner, collect(DISTINCT par.firstName) AS parents,
                          collect(DISTINCT c.firstName) AS kids, collect(DISTINCT sp.firstName) AS spouses""", k=kept)
    r = rows[0] if rows else {}
    t.check('the merged profile belongs to the account that accepted', r.get('owner') == mom_user, r)
    t.check("it keeps the tree's links (children and husband)",
            set(r.get('kids', [])) >= {'Me', 'Sis'} and 'Dad' in r.get('spouses', []), r)
    t.check('and the people she had added come along (her mother)', 'Nani' in r.get('parents', []), r)
    left = t.db("MATCH (p:Person) WHERE p.id IN $ids RETURN count(p) AS n", ids=[P['Mom'], own])[0]['n']
    t.check('only one of the two profiles is left', left == 1, left)

    # --- cancelling ------------------------------------------------------------------
    cousin = t.make_person(me_user, 'Cousin', gender='male')['id']
    s, inv3 = t.call('POST', f"/persons/{cousin}/invite", me_user)
    s, b = t.call('DELETE', f"/invites/{inv3['token']}", stranger)
    t.check('only whoever made the invite can cancel it (403)', s == 403, (s, b))
    s, b = t.call('DELETE', f"/invites/{inv3['token']}", me_user)
    s2, b2 = t.call_raw('GET', f"/invites/{inv3['token']}")
    t.check('a cancelled link stops working', s == 200 and s2 == 404, (s, s2, b2))
finally:
    t.db("""MATCH (i:ClaimInvite) OPTIONAL MATCH (p:Person {id: i.personId})
            WITH i, p WHERE p IS NULL OR p.lastName = $t DETACH DELETE i""", t=t.tag)
    t.finish()
