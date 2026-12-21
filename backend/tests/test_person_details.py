import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Optional person details: place of birth, date and place of death, maiden name, native
village, gotra, occupation. All optional; saved, read back, cleared, checked for bad
input, kept on merge, and only editable by the profile owner (or anyone if unclaimed).
Needs the test backend: python app.py --test
"""
from people_helpers import PeopleTest

DETAILS = {
    'birthPlace': 'Lucknow, Uttar Pradesh',
    'deathDate': '1998-03-14',
    'deathPlace': 'Varanasi',
    'maidenName': 'Pandey',
    'nativeVillage': 'Mahuli',
    'gotra': 'Kashyap',
    'occupation': 'Teacher',
}
KEYS = list(DETAILS)

t = PeopleTest('Person details')
try:
    me = t.make_user('Owner')
    other = t.make_user('Cousin')

    # Profiles below get a date of death; only relatives may then change them
    # (services/stewardship.py), so 'me' is their child or spouse.
    self_p = t.make_person(me, 'Self')
    t.claim(self_p['id'], me)

    def relate(kind, a, b):
        s, body = t.call('POST', '/relationships', me, {'type': kind, 'fromPersonId': a, 'toPersonId': b})
        assert s in (200, 201), f'could not link: {s} {body}'

    # --- all optional ----------------------------------------------------------
    plain = t.make_person(me, 'Plain')
    relate('parent', plain['id'], self_p['id'])
    t.check('a person can be created with none of the details', all(plain.get(k) in (None, '') for k in KEYS), plain)
    t.check('every detail field is present in the response', all(k in plain for k in KEYS), sorted(plain))

    # --- create with details -----------------------------------------------
    full = t.make_person(me, 'Full', **DETAILS)
    t.check('details given at creation are saved', all(full.get(k) == v for k, v in DETAILS.items()), full)
    _, again = t.get(full['id'], me)
    t.check('details read back from GET', all(again.get(k) == v for k, v in DETAILS.items()), again)

    # --- update, trim, clear -------------------------------------------------
    s, b = t.call('PUT', f"/persons/{plain['id']}", me, {'gotra': '  Bharadwaj  ', 'occupation': 'Farmer'})
    t.check('details can be added later', s == 200 and b.get('occupation') == 'Farmer', (s, b))
    t.check('spaces around a detail are trimmed', b.get('gotra') == 'Bharadwaj', b.get('gotra'))
    t.check('other details stay blank', not b.get('birthPlace') and not b.get('maidenName'), b)
    s, b = t.call('PUT', f"/persons/{plain['id']}", me, {'occupation': ''})
    t.check('a detail can be cleared', s == 200 and not b.get('occupation') and b.get('gotra') == 'Bharadwaj', b)
    s, b = t.call('PUT', f"/persons/{plain['id']}", me, {'firstName': 'Plain'})
    t.check('saving other fields leaves details alone', s == 200 and b.get('gotra') == 'Bharadwaj', b)

    for d in ['1950', '1950-04', '1950-04-21']:
        s, b = t.call('PUT', f"/persons/{plain['id']}", me, {'deathDate': d})
        t.check(f'date of death {d} is accepted', s == 200 and b.get('deathDate') == d, (s, b))

    # --- refused input ---------------------------------------------------------
    bad = [
        ({'deathDate': 'last year'}, 'a date of death that is not a date'),
        ({'deathDate': '21-04-1950'}, 'a date of death in the wrong order'),
        ({'gotra': 'x' * 201}, 'a detail over 200 characters'),
        ({'occupation': 42}, 'a detail that is not text'),
        ({'birthPlace': ['Lucknow']}, 'a detail that is a list'),
    ]
    for body, label in bad:
        s, b = t.call('PUT', f"/persons/{plain['id']}", me, body)
        t.check(f'refused: {label} (400)', s == 400, (s, b))
    s, b = t.call('POST', '/persons', me, {'firstName': 'Bad', 'lastName': t.tag, 'deathDate': 'soon'})
    t.check('refused at creation too: a bad date of death (400)', s == 400, (s, b))
    _, after = t.get(plain['id'], me)
    t.check('refused saves changed nothing', after.get('gotra') == 'Bharadwaj' and after.get('deathDate') == '1950-04-21', after)
    t.check('exactly 200 characters is allowed',
            t.call('PUT', f"/persons/{plain['id']}", me, {'nativeVillage': 'v' * 200})[0] == 200)

    # --- who may edit ------------------------------------------------------
    unclaimed = t.make_person(me, 'Ancestor')
    s, b = t.call('PUT', f"/persons/{unclaimed['id']}", other, {'nativeVillage': 'Mahuli'})
    t.check('family may add details to an unclaimed profile', s == 200 and b.get('nativeVillage') == 'Mahuli', (s, b))

    owned = t.make_person(me, 'Owned')
    t.claim(owned['id'], me)
    s, b = t.call('PUT', f"/persons/{owned['id']}", me, {'occupation': 'Engineer'})
    t.check('the owner may edit their own details', s == 200 and b.get('occupation') == 'Engineer', (s, b))
    for k in KEYS:
        s, b = t.call('PUT', f"/persons/{owned['id']}", other, {k: '1900' if k == 'deathDate' else 'changed'})
        t.check(f'someone else may not change {k} on a claimed profile (403)', s == 403, (s, b))
    _, still = t.get(owned['id'], me)
    t.check("the owner's details are unchanged", still.get('occupation') == 'Engineer' and not still.get('gotra'), still)

    # --- private profile hides details ------------------------------------------
    t.db("MATCH (p:Person {id: $id}) SET p.isPrivate = true", id=owned['id'])
    s, _ = t.get(owned['id'], other)
    t.check("a private profile's details are hidden from others (404)", s == 404, s)
    s, b = t.get(owned['id'], me)
    t.check('the owner still sees their private details', s == 200 and b.get('occupation') == 'Engineer', (s, b))

    # --- merge keeps details ---------------------------------------------------
    keep = t.make_person(me, 'Twin', gotra='Kashyap')
    dup = t.make_person(me, 'Twin', gotra='Other', maidenName='Dixit', birthPlace='Allahabad')
    s, b = t.call('POST', '/merges', me, {'keepId': keep['id'], 'duplicateId': dup['id']})
    t.check('merge succeeds', s == 200, (s, b))
    _, merged = t.get(keep['id'], me)
    t.check("merge keeps the kept person's own detail", merged.get('gotra') == 'Kashyap', merged.get('gotra'))
    t.check('merge fills blank details from the duplicate',
            merged.get('maidenName') == 'Dixit' and merged.get('birthPlace') == 'Allahabad', merged)
    t.check('merge leaves details neither had blank', not merged.get('occupation'), merged.get('occupation'))

    # --- deceased yes/no ---------------------------------------------------------
    living = t.make_person(me, 'Living')
    relate('parent', living['id'], self_p['id'])
    t.check('a new person is living by default', living.get('deceased') is False, living.get('deceased'))
    s, b = t.call('PUT', f"/persons/{living['id']}", me, {'deceased': True})
    t.check('a person can be marked deceased without a date', s == 200 and b.get('deceased') is True and not b.get('deathDate'), (s, b))
    s, b = t.call('PUT', f"/persons/{living['id']}", me, {'deceased': False})
    t.check('deceased can be turned off again', s == 200 and b.get('deceased') is False, (s, b))
    for v in ['yes', 1, 'true']:
        s, b = t.call('PUT', f"/persons/{living['id']}", me, {'deceased': v})
        t.check(f'refused: deceased = {v!r} (400)', s == 400, (s, b))
    dated = t.make_person(me, 'Dated', deathDate='1960')
    relate('spouse', dated['id'], self_p['id'])
    t.check('a death date marks the person deceased', dated.get('deceased') is True, dated)
    placed = t.make_person(me, 'Placed', deathPlace='Prayagraj')
    t.check('a death place marks the person deceased', placed.get('deceased') is True, placed)
    s, b = t.call('PUT', f"/persons/{dated['id']}", me, {'deceased': False})
    t.check('someone with a death date stays deceased', b.get('deceased') is True, (s, b))
    s, late = t.call('POST', '/persons', me, {'firstName': 'Late', 'lastName': t.tag, 'deceased': True})
    t.check('deceased can be set at creation', s == 201 and late.get('deceased') is True, (s, late))
    mine = t.make_person(me, 'Mine')
    t.claim(mine['id'], me)
    s, b = t.call('PUT', f"/persons/{mine['id']}", other, {'deceased': True})
    t.check("someone else may not mark a claimed profile deceased (403)", s == 403, (s, b))
    t.check('...and it stays living', t.get(mine['id'], me)[1].get('deceased') is False)

    # the tree shows it
    t.call('POST', '/relationships', me, {'type': 'parent', 'fromPersonId': late['id'], 'toPersonId': living['id']})
    s, tree = t.call('GET', f"/persons/{living['id']}/tree?up=1&down=0", me)
    shown = {p['id']: p for p in (tree or {}).get('people', [])}
    t.check('the tree marks a deceased parent', shown.get(late['id'], {}).get('deceased') is True, (s, list(shown)))
    t.check('the tree shows a living person as not deceased', shown.get(living['id'], {}).get('deceased') is False, shown.get(living['id']))

    keep2 = t.make_person(me, 'Twin2')
    dup2 = t.make_person(me, 'Twin2', deceased=True)
    t.call('POST', '/merges', me, {'keepId': keep2['id'], 'duplicateId': dup2['id']})
    t.check('merge keeps deceased from the duplicate', t.get(keep2['id'], me)[1].get('deceased') is True)
except (AssertionError, KeyError, TypeError) as e:
    t.check('setup', False, e)
finally:
    t.finish()
