import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Deceased profiles: only descendants, siblings and current spouses (and the site admin) may
change them; a steward settles disputes; every change is kept and can be undone.
Rules: services/stewardship.py. Needs the test backend: python app.py --test
"""
import os

from people_helpers import PeopleTest

t = PeopleTest('Deceased profiles')
try:
    son, grandson, sister, widow, ex, stranger = (t.make_user(n) for n in
                                                  ('Son', 'Grandson', 'Sister', 'Widow', 'Ex', 'Stranger'))

    def link(user, kind, a, b, **extra):
        s, body = t.call('POST', '/relationships', user, {'type': kind, 'fromPersonId': a, 'toPersonId': b, **extra})
        assert s in (200, 201), f'could not link: {s} {body}'
        return body

    # Great-grandpa -> Grandpa (deceased, added by Grandson) and Sister; Grandpa -> Son -> Grandson;
    # Grandpa married to Widow (current) and Ex (previous)
    ggp = t.make_person(grandson, 'Greatgrandpa', deceased=True)
    gp = t.make_person(grandson, 'Grandpa', deathDate='1970')
    son_p = t.make_person(grandson, 'Sonny')
    gs_p = t.make_person(grandson, 'Grandkid')
    sis_p = t.make_person(grandson, 'Sis')
    wid_p = t.make_person(grandson, 'Widowed')
    ex_p = t.make_person(grandson, 'Former')
    str_p = t.make_person(stranger, 'Unrelated')
    link(grandson, 'parent', ggp['id'], gp['id'])
    link(grandson, 'parent', ggp['id'], sis_p['id'])
    link(grandson, 'parent', gp['id'], son_p['id'])
    link(grandson, 'parent', son_p['id'], gs_p['id'])
    link(grandson, 'spouse', gp['id'], wid_p['id'])
    link(grandson, 'spouse', gp['id'], ex_p['id'], status='previous')
    for p, u in ((son_p, son), (gs_p, grandson), (sis_p, sister), (wid_p, widow), (ex_p, ex), (str_p, stranger)):
        t.claim(p['id'], u)
    gid = gp['id']
    put = lambda user, body: t.call('PUT', f'/persons/{gid}', user, body)
    care = lambda user: t.call('GET', f'/persons/{gid}/care', user)[1]

    # --- who may edit ------------------------------------------------------
    c = care(stranger)
    t.check('the rule applies to a deceased, unclaimed profile', c.get('applies') is True, c)
    t.check('a stranger is told they cannot edit', c.get('canEdit') is False and c.get('me') is None, c)
    s, b = put(stranger, {'occupation': 'Farmer'})
    t.check('a stranger may not change a deceased profile (403)', s == 403, (s, b))
    s, b = put(ex, {'occupation': 'Farmer'})
    t.check('a previous spouse may not change it (403)', s == 403, (s, b))
    s, b = t.call('PUT', f'/persons/{gid}', stranger, {'photoUrl': 'https://example.test/a.jpg'})
    t.check("a stranger may not change a deceased person's picture (403)", s == 403, (s, b))
    for user, who, value in ((son, 'child', 'Teacher'), (grandson, 'grandchild', 'Farmer'),
                             (sister, 'sibling', 'Priest'), (widow, 'current spouse', 'Poet')):
        s, b = put(user, {'occupation': value})
        t.check(f'a {who} may change it', s == 200 and b.get('occupation') == value, (s, b))
    c = care(son)
    t.check("care names the user's relation", (c.get('me') or {}).get('relation') == 'child', c.get('me'))
    t.check('a relative is told they can edit', c.get('canEdit') is True, c)

    # links someone flagged as wrong don't count
    t.db("MATCH (:Person {id: $a})-[r:PARENT_OF]->(:Person {id: $b}) SET r.flaggedBy = ['someone']",
         a=ggp['id'], b=sis_p['id'])
    s, b = put(sister, {'occupation': 'Priest'})
    t.check('a sibling through a flagged link may not change it (403)', s == 403, (s, b))
    t.db("MATCH (:Person {id: $a})-[r:PARENT_OF]->(:Person {id: $b}) REMOVE r.flaggedBy", a=ggp['id'], b=sis_p['id'])

    # living profiles are unchanged: anyone signed in may add to an unclaimed one
    alive = t.make_person(grandson, 'Alive')
    s, b = t.call('PUT', f"/persons/{alive['id']}", stranger, {'occupation': 'Doctor'})
    t.check('a living unclaimed profile is still open to family edits', s == 200, (s, b))
    c = t.call('GET', f"/persons/{alive['id']}/care", stranger)[1]
    t.check('the rule does not apply to the living', c.get('applies') is False and c.get('canEdit') is True, c)

    # --- steward -----------------------------------------------------------
    c = care(son)
    t.check('the person who added the profile is the steward by default',
            (c.get('steward') or {}).get('userId') == grandson, c.get('steward'))
    t.check('a closer relative is offered to take over', c.get('canTakeOver') is True, c)
    s, b = t.call('POST', f'/persons/{gid}/steward', sister, {'action': 'take'})
    t.check('an equally close relative may not take over (403)', s == 403, (s, b))
    s, b = t.call('POST', f'/persons/{gid}/steward', son, {'action': 'take'})
    t.check('a child may take over from a grandchild', s == 200 and b['steward']['userId'] == son, (s, b))
    s, b = t.call('POST', f'/persons/{gid}/steward', grandson, {'action': 'take'})
    t.check('the grandchild may not take it back (403)', s == 403, (s, b))
    s, b = t.call('POST', f'/persons/{gid}/steward', stranger, {'action': 'take'})
    t.check('a stranger may not become steward (403)', s == 403, (s, b))
    c = care(son)
    t.check('the steward sees who they can hand over to',
            {r['userId'] for r in c.get('relatives', [])} >= {grandson, sister, widow}, c.get('relatives'))
    t.check('the previous spouse is not among them', ex not in {r['userId'] for r in c.get('relatives', [])})
    s, b = t.call('POST', f'/persons/{gid}/steward', son, {'action': 'handover', 'toUserId': stranger})
    t.check('the steward may not hand over to a stranger (400)', s == 400, (s, b))
    s, b = t.call('POST', f'/persons/{gid}/steward', grandson, {'action': 'handover', 'toUserId': widow})
    t.check('only the steward may hand over (403)', s == 403, (s, b))
    s, b = t.call('POST', f'/persons/{gid}/steward', son, {'action': 'handover', 'toUserId': widow})
    t.check('the steward may hand over to the spouse', s == 200 and b['steward']['userId'] == widow, (s, b))

    # --- disputes ----------------------------------------------------------
    put(grandson, {'gotra': 'Bharadwaj'})
    s, b = t.call('POST', f'/persons/{gid}/disputes', sister, {'field': 'gotra', 'value': 'Kashyap', 'note': 'Per Pandit-ji'})
    t.check('a sibling may dispute a detail', s == 201 and len(b.get('disputes', [])) == 1, (s, b))
    d = b['disputes'][0]
    t.check('the dispute shows both values', d['value'] == 'Kashyap' and d['current'] == 'Bharadwaj', d)
    s, b = t.call('POST', f'/persons/{gid}/disputes', son, {'field': 'gotra', 'value': 'Vatsa'})
    t.check('a detail is disputed once at a time (409)', s == 409, (s, b))
    s, b = t.call('POST', f'/persons/{gid}/disputes', stranger, {'field': 'gotra', 'value': 'Vatsa'})
    t.check('a stranger may not dispute (403)', s == 403, (s, b))
    s, b = t.call('POST', f'/persons/{gid}/disputes', son, {'field': 'occupation', 'value': 'Poet'})
    t.check('disputing with the value it already has is refused (400)', s == 400, (s, b))
    s, b = t.call('POST', f'/persons/{gid}/disputes', son, {'field': 'claimedBy', 'value': son})
    t.check('only details can be disputed (400)', s == 400, (s, b))
    s, b = put(grandson, {'gotra': 'Vatsa'})
    t.check('while disputed, a non-steward may not change that detail (403)', s == 403, (s, b))
    s, b = put(grandson, {'nativeVillage': 'Mahuli'})
    t.check('...but may change other details', s == 200, (s, b))
    c = care(grandson)
    t.check('only the steward is offered to settle it', c['disputes'][0]['canResolve'] is False and
            care(widow)['disputes'][0]['canResolve'] is True)
    s, b = t.call('POST', f"/persons/{gid}/disputes/{d['id']}", son, {'decision': 'accept'})
    t.check('a non-steward may not settle a dispute (403)', s == 403, (s, b))
    s, b = t.call('POST', f"/persons/{gid}/disputes/{d['id']}", widow, {'decision': 'accept'})
    t.check('the steward may accept a dispute', s == 200 and not b.get('disputes'), (s, b))
    t.check('...which changes the detail', t.get(gid, son)[1].get('gotra') == 'Kashyap')

    # the steward is part of a dispute about their own change: only the admin settles it
    put(widow, {'birthPlace': 'Varanasi'})
    s, b = t.call('POST', f'/persons/{gid}/disputes', son, {'field': 'birthPlace', 'value': 'Prayagraj'})
    d2 = b['disputes'][0]
    c = care(widow)
    t.check('a steward is not offered to settle a dispute over their own change',
            c['disputes'][0]['canResolve'] is False and c['disputes'][0]['needsAdmin'] is True, c['disputes'])
    s, b = t.call('POST', f"/persons/{gid}/disputes/{d2['id']}", widow, {'decision': 'keep'})
    t.check('...and may not settle it (403)', s == 403, (s, b))
    s, b = t.call('POST', f"/persons/{gid}/disputes/{d2['id']}", grandson, {'decision': 'withdraw'})
    t.check('only whoever raised a dispute may withdraw it (403)', s == 403, (s, b))
    admins = [a.strip() for a in os.getenv('ADMIN_USER_IDS', '').split(',') if a.strip()]
    admin = admins[0] if admins else None
    made_admin = False
    if admin and not t.db("MATCH (u:User {id: $id}) RETURN u.id AS id", id=admin):
        t.db("CREATE (:User {id: $id, email: $e, firstName: 'Admin', lastName: $tag, emailVerified: true})",
             id=admin, e=f'admin.{t.tag}@example.test', tag=t.tag)
        made_admin = True
    if admin:
        s, b = t.call('POST', f"/persons/{gid}/disputes/{d2['id']}", admin, {'decision': 'keep'})
        t.check('the site admin settles it', s == 200 and not b.get('disputes'), (s, b))
        t.check('...keeping the value', t.get(gid, son)[1].get('birthPlace') == 'Varanasi')
        s, b = put(admin, {'bio': 'Kind man'})
        t.check('the admin may change any deceased profile', s == 200, (s, b))
    else:
        s, b = t.call('POST', f"/persons/{gid}/disputes/{d2['id']}", son, {'decision': 'withdraw'})
        t.check('whoever raised a dispute may withdraw it', s == 200 and not b.get('disputes'), (s, b))

    # --- history and undo --------------------------------------------------
    c = care(son)
    h = c.get('history', [])
    t.check('every change is kept', len(h) >= 6, len(h))
    t.check('changes say who made them', h and h[0]['byName'] and h[0]['changes'], h[:1])
    put(son, {'occupation': 'Wrong job'})
    last = care(son)['history'][0]
    t.check('the latest change records old and new values',
            last['changes'] == [{'field': 'occupation', 'from': 'Poet', 'to': 'Wrong job'}], last)
    s, b = t.call('POST', f"/persons/{gid}/history/{last['id']}/undo", stranger)
    t.check('a stranger may not undo a change (403)', s == 403, (s, b))
    s, b = t.call('POST', f"/persons/{gid}/history/{last['id']}/undo", grandson)
    t.check('a relative may undo a change', s == 200 and t.get(gid, son)[1].get('occupation') == 'Poet', (s, b))
    t.check('the undo is itself kept', b['history'][0].get('undoes') == last['id'], b['history'][:1])
    s, b = t.call('POST', f"/persons/{gid}/history/not-an-edit/undo", son)
    t.check('undoing an unknown change is 404', s == 404, (s, b))

    # --- deleting a person removes their history ---------------------------------
    gone = t.make_person(grandson, 'Gone')
    t.call('PUT', f"/persons/{gone['id']}", grandson, {'occupation': 'x'})
    s, _ = t.call('DELETE', f"/persons/{gone['id']}", grandson)
    left = t.db("MATCH (e:PersonEdit) WHERE NOT (e)-[:EDIT_OF]->() RETURN count(e) AS n")[0]['n']
    t.check('deleting a person deletes their history', s == 200 and left == 0, (s, left))

    if made_admin:
        t.db("MATCH (u:User {id: $id}) DETACH DELETE u", id=admin)
except (AssertionError, KeyError, TypeError, IndexError) as e:
    t.check('setup', False, repr(e))
finally:
    t.finish()
