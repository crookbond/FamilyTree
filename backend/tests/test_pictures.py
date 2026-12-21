import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Profile pictures, profile links and AI pictures (rules: services/photos.py).

People, from the kinship seed:
  owner     the seed user, who claimed Arjun
  family    a second account that claims Arjun's child (family of everyone near Arjun)
  stranger  a third account that claims someone from another family (more than 6 links away)

Checks:
  1. real photo: only the owner on a claimed profile; on an unclaimed one, family but not strangers
  2. private pictures: anyone may put one on anyone; only they see it, in the tree too
  3. AI pictures: made from relatives' photos only; labelled with who made it; only its maker can
     replace or delete it; anyone may keep their own private AI picture; a real photo wins
  4. profile links: same rule as the real photo; only web links
  5. bad files and bad names are refused
Leaves the database as it found it.
"""
import io
import sys

import requests
from neo4j import GraphDatabase
from PIL import Image, ImageDraw

from kin_oracle import ensure_seed

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

API = testenv.API_URL
failures, passed = [], 0
FAMILY_USER, STRANGER_USER = 'pic-test-family', 'pic-test-stranger'


def check(name, ok, detail=''):
    global passed
    if ok:
        passed += 1
        print(f'  PASS  {name}')
    else:
        failures.append(f'{name}: {detail}')
        print(f'  FAIL  {name}\n        {detail}')


def jpeg(color):
    buf = io.BytesIO()
    img = Image.new('RGB', (300, 400), color)
    draw = ImageDraw.Draw(img)  # a face shape, so different framings of it differ
    draw.ellipse((70, 70, 230, 290), fill='#c8946f')
    draw.ellipse((115, 150, 135, 170), fill='#222')
    draw.ellipse((165, 150, 185, 170), fill='#222')
    img.save(buf, 'JPEG')
    return buf.getvalue()


def main():
    oracle = ensure_seed(testenv.DATABASE)
    me = oracle.me
    child = sorted(oracle.children(me))[0]
    father = next(p for p in oracle.parents(me) if oracle.sex(p) == 'M')
    mother = next(p for p in oracle.parents(me) if oracle.sex(p) == 'F')
    grandfather = next(p for p in oracle.parents(father) if oracle.sex(p) == 'M')
    near = oracle.within(me, 7)
    stranger_person = next(p for p in sorted(oracle.people) if p not in near)
    H = {'owner': testenv.auth_header(oracle.user), 'family': testenv.auth_header(FAMILY_USER),
         'stranger': testenv.auth_header(STRANGER_USER)}

    driver = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD),
                                  notifications_min_severity='OFF')
    touched = [me, child, father, mother, grandfather, stranger_person]
    with driver.session(database=testenv.DATABASE) as s:
        before = {r['id']: r['props'] for r in s.run(
            """UNWIND $ids AS id MATCH (p:Person {id: id})
               RETURN p.id AS id, p {.photoUrl, .photoBy, .photoAt, .aiPhotoUrl, .aiPhotoBy, .aiPhotoAt,
                                     .aiPhotoFrom, .aiPhotoModel, .profileLinks, .claimedBy} AS props""", ids=touched)}
        for uid, pid, first in ((FAMILY_USER, child, 'Fam'), (STRANGER_USER, stranger_person, 'Stran')):
            s.run("""MERGE (u:User {id: $u}) SET u.firstName = $first, u.lastName = 'Tester',
                     u.email = $u + '@example.test'
                     WITH u MATCH (p:Person {id: $p}) SET p.claimedBy = $u""", u=uid, p=pid, first=first).consume()

    def up(who, pid, color, visibility='everyone'):
        return requests.post(f'{API}/persons/{pid}/photo', headers=H[who], timeout=30,
                             files={'file': ('p.jpg', jpeg(color), 'image/jpeg')}, data={'visibility': visibility})

    def pics(who, pid):
        return requests.get(f'{API}/persons/{pid}/pictures', headers=H[who], timeout=30).json()

    def tree_photo(who, pid, root='me'):
        t = requests.get(f'{API}/persons/{root}/tree', params={'up': 2, 'down': 1}, headers=H[who], timeout=60).json()
        return next(((p['photoUrl'], p.get('photoKind')) for p in t['people'] if p['id'] == pid), (None, None))

    try:
        print('1. Real photo')
        r = up('owner', me, 'red')
        check('owner sets their own photo', r.status_code == 200 and r.json()['photoKind'] == 'real', r.text[:200])
        owner_photo = r.json().get('realPhotoUrl')
        check('the photo file is served', requests.get(SERVER(owner_photo), timeout=30).headers.get('Content-Type') == 'image/jpeg')
        check('family cannot change a claimed profile\'s photo', up('family', me, 'blue').status_code == 403)
        check('a stranger cannot either', up('stranger', me, 'blue').status_code == 403)
        r = requests.put(f'{API}/persons/{me}', json={'photoUrl': 'https://example.com/x.jpg'}, headers=H['family'], timeout=30)
        check('nor through the general profile update', r.status_code == 403, r.status_code)
        r = up('family', father, 'green')
        check('family sets an unclaimed relative\'s photo', r.status_code == 200, r.text[:200])
        check('a stranger cannot', up('stranger', father, 'blue').status_code == 403)
        r = requests.put(f'{API}/persons/{father}', json={'photoUrl': 'https://example.com/x.jpg'}, headers=H['stranger'], timeout=30)
        check('nor through the general profile update', r.status_code == 403, r.status_code)
        check('everyone sees the real photo in the tree', tree_photo('owner', me)[0] == owner_photo)

        print('2. Private pictures ("just for me")')
        def seen_by(who, pid):
            """The picture this user gets for pid from every read path: panel, person, tree, search."""
            panel = pics(who, pid)['photoUrl']
            person = requests.get(f'{API}/persons/{pid}', headers=H[who], timeout=30).json().get('photoUrl')
            search = next((p.get('photoUrl') for p in requests.get(f'{API}/persons/search', headers=H[who],
                           timeout=60).json() if p['id'] == pid), 'missing')
            return {'panel': panel, 'person': person, 'tree': tree_photo(who, pid, root=pid)[0], 'search': search}

        # allowed: anyone, on anyone
        r = up('stranger', me, 'purple', 'me')
        check('allowed: a stranger puts a private picture on a claimed profile (Arjun)',
              r.status_code == 200 and r.json()['photoKind'] == 'mine', r.text[:200])
        stranger_pic = r.json().get('photoUrl')
        r = up('stranger', father, 'teal', 'me')
        check('allowed: a stranger puts one on an unclaimed person outside their family',
              r.status_code == 200 and r.json()['photoKind'] == 'mine', r.text[:200])
        r = up('family', me, 'pink', 'me')
        check('allowed: family puts their own on Arjun too', r.status_code == 200, r.text[:200])
        family_pic = r.json().get('photoUrl')
        r = up('owner', me, 'olive', 'me')
        check('allowed: the owner keeps a private picture of themselves', r.status_code == 200, r.text[:200])
        owner_pic = r.json().get('photoUrl')
        r = up('owner', child, 'orange', 'me')
        check('allowed: the owner keeps one of their child', r.status_code == 200, r.text[:200])

        # each user sees only their own, through every read path
        for who, want in (('stranger', stranger_pic), ('family', family_pic), ('owner', owner_pic)):
            got = seen_by(who, me)
            check(f'{who} sees only their own picture of Arjun everywhere',
                  all(v == want for v in got.values()), got)
        check('the child sees their own profile without the owner\'s picture', pics('family', child)['photoUrl'] is None)
        check('nobody\'s private picture is offered as another user\'s AI source',
              all(x['photoUrl'] != stranger_pic for x in requests.get(
                  f'{API}/persons/{grandfather}/ai-photo/sources', headers=H['owner'], timeout=60).json()))

        # refused
        r = requests.post(f'{API}/persons/{me}/photo', files={'file': ('p.jpg', jpeg('red'), 'image/jpeg')},
                          data={'visibility': 'me'}, timeout=30)
        check('refused: signed out', r.status_code == 401, r.status_code)
        r = up('stranger', 'no-such-person', 'red', 'me')
        check('refused: a person that does not exist', r.status_code == 404, r.status_code)
        r = requests.post(f'{API}/persons/{me}/photo', headers=H['stranger'], data={'visibility': 'me'},
                          files={'file': ('x.jpg', b'not an image', 'image/jpeg')}, timeout=30)
        check('refused: a file that is not an image', r.status_code == 400, r.status_code)
        r = up('stranger', me, 'red', 'friends')
        check('refused: an unknown visibility', r.status_code == 400, r.status_code)
        r = requests.post(f'{API}/persons/{me}/photo', headers=testenv.auth_header('pic-test-nobody'),
                          files={'file': ('p.jpg', jpeg('red'), 'image/jpeg')}, data={'visibility': 'me'}, timeout=30)
        check('refused: a token for an account that does not exist', r.status_code in (401, 404), r.status_code)
        r = requests.put(f'{API}/persons/{me}', json={'photoUrl': stranger_pic}, headers=H['stranger'], timeout=30)
        check('refused: making a private picture someone\'s profile photo without the right', r.status_code == 403,
              r.status_code)

        # one user's actions never touch another's picture
        requests.delete(f'{API}/persons/{me}/photo', params={'visibility': 'me'}, headers=H['owner'], timeout=30)
        check('the owner removing theirs leaves the stranger\'s', pics('stranger', me)['photoUrl'] == stranger_pic)
        check('and family\'s', pics('family', me)['photoUrl'] == family_pic)
        r = up('family', me, 'navy', 'me')
        check('family replacing theirs leaves the stranger\'s', pics('stranger', me)['photoUrl'] == stranger_pic)
        check('and family\'s old file is deleted', requests.get(SERVER(family_pic), timeout=30).status_code == 404)
        r = requests.delete(f'{API}/persons/{me}/photo', params={'visibility': 'me'}, headers=H['stranger'], timeout=30)
        check('the stranger removes theirs and sees the profile photo again',
              r.status_code == 200 and r.json()['photoUrl'] == owner_photo, r.text[:200])
        check('and its file is gone', requests.get(SERVER(stranger_pic), timeout=30).status_code == 404)
        check('family still has theirs', pics('family', me)['photoKind'] == 'mine')
        r = requests.delete(f'{API}/persons/{me}/photo', params={'visibility': 'me'}, headers=H['stranger'], timeout=30)
        check('removing a private picture you don\'t have changes nothing',
              r.status_code == 200 and pics('family', me)['photoKind'] == 'mine', r.status_code)

        print('3. AI pictures')
        up('owner', mother, 'yellow')
        src = requests.get(f'{API}/persons/{grandfather}/ai-photo/sources', headers=H['owner'], timeout=60).json()
        ids = {x['id'] for x in src}
        check('sources are relatives with photos the user can see (their private ones too)',
              {father, mother, me, child} <= ids and stranger_person not in ids,
              [x['name'] for x in src][:6])
        check('sources say how they are related', next(x for x in src if x['id'] == father)['relation'] == 'son', src[:2])
        r = requests.post(f'{API}/persons/{grandfather}/ai-photo/generate', json={'sourceIds': [stranger_person]},
                          headers=H['owner'], timeout=120)
        check('a non-relative\'s photo cannot be used', r.status_code == 403, r.status_code)
        r = requests.post(f'{API}/persons/{grandfather}/ai-photo/generate',
                          json={'sourceIds': [father, mother], 'note': 'moustache'}, headers=H['owner'], timeout=120)
        check('a picture is made from father and mother', r.status_code == 200 and r.json()['canShare'], r.text[:200])
        draft = r.json()
        check('the draft image is served', requests.get(SERVER(draft['url']), timeout=30).status_code == 200)
        r = requests.post(f'{API}/persons/{grandfather}/ai-photo', json={'draftId': draft['draftId']}, headers=H['family'], timeout=30)
        check('someone else cannot save your draft', r.status_code == 404, r.status_code)
        r = requests.post(f'{API}/persons/{grandfather}/ai-photo', json={'draftId': draft['draftId'], 'visibility': 'everyone'},
                          headers=H['owner'], timeout=30)
        check('the maker saves it for everyone', r.status_code == 200 and r.json()['photoKind'] == 'ai', r.text[:200])
        seen = pics('family', grandfather)
        check('family sees it, labelled with its maker',
              seen['photoKind'] == 'ai' and seen['aiPhoto']['byName'] == 'Arjun Dube', seen.get('aiPhoto'))
        check('family may not replace it', not seen['canReplaceAi'])
        d2 = requests.post(f'{API}/persons/{grandfather}/ai-photo/generate', json={'sourceIds': [father]},
                           headers=H['family'], timeout=120).json()
        check('family is told they cannot share theirs', d2.get('canShare') is False, d2)
        r = requests.post(f'{API}/persons/{grandfather}/ai-photo', json={'draftId': d2['draftId'], 'visibility': 'everyone'},
                          headers=H['family'], timeout=30)
        check('and saving it for everyone is refused', r.status_code == 403, r.status_code)
        r = requests.post(f'{API}/persons/{grandfather}/ai-photo', json={'draftId': d2['draftId'], 'visibility': 'me'},
                          headers=H['family'], timeout=30)
        check('but they can keep it for themselves', r.status_code == 200 and r.json()['photoKind'] == 'mine-ai', r.text[:200])
        check('which the maker does not see', pics('owner', grandfather)['photoKind'] == 'ai')
        r = requests.delete(f'{API}/persons/{grandfather}/ai-photo', headers=H['family'], timeout=30)
        check('family cannot delete the maker\'s AI picture', r.status_code == 403)
        up('owner', grandfather, 'gray')
        check('a real photo shows instead of the AI one', pics('stranger', grandfather)['photoKind'] == 'real')
        r = requests.delete(f'{API}/persons/{grandfather}/ai-photo', headers=H['owner'], timeout=30)
        check('the maker deletes it', r.status_code == 200 and r.json()['aiPhoto'] is None, r.text[:200])

        print('3b. Imagine controls')
        gen_url = f'{API}/persons/{grandfather}/ai-photo/generate'
        def imagine(who='owner', **body):
            return requests.post(gen_url, json=body, headers=H[who] if who else {}, timeout=120)
        o = requests.get(f'{API}/persons/{grandfather}/ai-photo/options', headers=H['owner'], timeout=30).json()
        check('options list the models, with one default',
              any(m['name'] == 'stub' and m['default'] for m in o.get('models', [])), o.get('models'))
        check('options list styles, expressions and features',
              {'photo', 'vintage', 'sketch'} <= set(o['styles']) and 'smiling' in o['expressions']
              and 'glasses' in o['features'], o)
        check('options start from a sensible age', 1 <= o['defaultAge'] <= 100, o['defaultAge'])
        both = [{'id': father, 'weight': 70}, {'id': mother, 'weight': 30}]
        r = imagine(sources=both, age=40, style='vintage', expression='smiling', features=['glasses', 'moustache'],
                    note='at a wedding', count=3)
        d = r.json()
        check('allowed: 3 variations with look-alike shares, age, style and features',
              r.status_code == 200 and len(d['drafts']) == 3 and len({x['url'] for x in d['drafts']}) == 3, r.text[:200])
        prompt = d.get('prompt', '')
        check('the model is told every choice', all(w in prompt for w in (
            '70%', '30%', 'about 40 years old', 'faded photograph', 'smiling', 'glasses', 'moustache', 'at a wedding')),
              prompt)
        get = lambda u: requests.get(SERVER(u), timeout=30).content
        a = imagine(sources=both, seed=4242).json()['drafts'][0]
        b = imagine(sources=both, seed=4242).json()['drafts'][0]
        c = imagine(sources=both, seed=777).json()['drafts'][0]
        check('the same framing (seed) gives the same picture', a['seed'] == 4242 and get(a['url']) == get(b['url']))
        check('another seed gives a different one', get(a['url']) != get(c['url']))
        only_dad = get(imagine(sources=[{'id': father, 'weight': 100}, {'id': mother, 'weight': 0}], seed=5).json()['drafts'][0]['url'])
        only_mum = get(imagine(sources=[{'id': father, 'weight': 0}, {'id': mother, 'weight': 100}], seed=5).json()['drafts'][0]['url'])
        check('the look-alike share changes the picture', only_dad != only_mum)
        styles = {get(imagine(sources=both, style=st, seed=5).json()['drafts'][0]['url']) for st in o['styles']}
        check('every style gives a different picture', len(styles) == len(o['styles']))
        r = requests.post(f'{API}/persons/{grandfather}/ai-photo', json={'draftId': d['drafts'][1]['draftId'], 'visibility': 'me'},
                          headers=H['owner'], timeout=30)
        check('allowed: keep the second variation just for me', r.status_code == 200 and r.json()['photoKind'] == 'mine-ai',
              r.text[:200])
        requests.delete(f'{API}/persons/{grandfather}/photo', params={'visibility': 'me'}, headers=H['owner'], timeout=30)

        refused = [
            ('5 variations at once', dict(sources=both, count=5), 400),
            ('0 variations', dict(sources=both, count=0), 400),
            ('a look-alike share over 100', dict(sources=[{'id': father, 'weight': 150}]), 400),
            ('a negative look-alike share', dict(sources=[{'id': father, 'weight': -1}]), 400),
            ('every share at 0', dict(sources=[{'id': father, 'weight': 0}, {'id': mother, 'weight': 0}]), 400),
            ('age 0', dict(sources=both, age=0), 400),
            ('age 101', dict(sources=both, age=101), 400),
            ('age as text', dict(sources=both, age='forty'), 400),
            ('an unknown style', dict(sources=both, style='anime'), 400),
            ('an unknown expression', dict(sources=both, expression='angry'), 400),
            ('an unknown feature', dict(sources=both, features=['tattoo']), 400),
            ('a model that is not set up', dict(sources=both, model='dall-e'), 400),
            ('a note over 300 characters', dict(sources=both, note='x' * 301), 400),
            ('a seed that is not a number', dict(sources=both, seed='abc'), 400),
            ('no relatives', dict(sources=[]), 400),
            ('more than 6 relatives', dict(sources=[{'id': father, 'weight': 10}] * 7), 400),
            ('a stranger\'s photo', dict(sources=[{'id': stranger_person, 'weight': 50}]), 403),
        ]
        for label, body, want in refused:
            r = imagine(**body)
            check(f'refused: {label}', r.status_code == want, f'{r.status_code} {r.text[:120]}')
        r = imagine(None, sources=both)
        check('refused: signed out', r.status_code == 401, r.status_code)
        r = requests.get(f'{API}/persons/no-such-person/ai-photo/options', headers=H['owner'], timeout=30)
        check('refused: options for a person who does not exist', r.status_code == 404, r.status_code)

        print('4. Profile links')
        links = [{'url': 'linkedin.com/in/arjun'}, {'label': 'My site', 'url': 'https://arjun.example.com'}]
        r = requests.put(f'{API}/persons/{me}/profile-links', json={'links': links}, headers=H['owner'], timeout=30)
        got = r.json().get('profileLinks', [])
        check('owner adds links, named and made https', r.status_code == 200 and got[0] ==
              {'label': 'LinkedIn', 'url': 'https://linkedin.com/in/arjun'} and got[1]['label'] == 'My site', got)
        r = requests.put(f'{API}/persons/{me}/profile-links', json={'links': [{'url': 'javascript:alert(1)'}]},
                         headers=H['owner'], timeout=30)
        check('non-web links are refused', r.status_code == 400, r.status_code)
        r = requests.put(f'{API}/persons/{me}/profile-links', json={'links': []}, headers=H['family'], timeout=30)
        check('family cannot change a claimed profile\'s links', r.status_code == 403)
        r = requests.put(f'{API}/persons/{father}/profile-links', json={'links': [{'url': 'https://findagrave.com/x'}]},
                         headers=H['family'], timeout=30)
        check('family adds links to an unclaimed relative', r.status_code == 200 and r.json()['profileLinks'][0]['label'] == 'Find a Grave')
        r = requests.put(f'{API}/persons/{father}/profile-links', json={'links': []}, headers=H['stranger'], timeout=30)
        check('a stranger cannot', r.status_code == 403)

        print('5. Bad input')
        r = requests.post(f'{API}/persons/{me}/photo', headers=H['owner'], data={'visibility': 'everyone'},
                          files={'file': ('x.jpg', b'<html>not an image</html>', 'image/jpeg')}, timeout=30)
        check('a file that is not an image is refused', r.status_code == 400, r.status_code)
        r = requests.get(f'{API}/photos/..%2F..%2Fapp.py', timeout=30)
        check('a file name outside the pictures is refused', r.status_code == 404, r.status_code)
        r = requests.get(f'{API}/persons/{me}/pictures', timeout=30)
        check('pictures need a sign-in', r.status_code == 401, r.status_code)
    finally:
        # put everything back: drop new pictures (files and edges), restore properties, remove test users
        for who in H:
            for pid in touched:
                requests.delete(f'{API}/persons/{pid}/photo', params={'visibility': 'me'}, headers=H[who], timeout=30)
        with driver.session(database=testenv.DATABASE) as s:
            after = {r['id']: r for r in s.run("UNWIND $ids AS id MATCH (p:Person {id: id}) "
                                               "RETURN p.id AS id, p.photoUrl AS a, p.aiPhotoUrl AS b", ids=touched)}
        for pid, r in after.items():
            for url in (r['a'], r['b']):
                if url and url != before[pid].get('photoUrl') and url != before[pid].get('aiPhotoUrl'):
                    import os
                    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                     'uploads', testenv.DATABASE, url.rsplit('/', 1)[-1])
                    if os.path.isfile(p):
                        os.remove(p)
        with driver.session(database=testenv.DATABASE) as s:
            for pid, props in before.items():
                s.run("MATCH (p:Person {id: $id}) SET p += $props", id=pid, props=props).consume()
            s.run("MATCH (u:User) WHERE u.id IN $ids DETACH DELETE u", ids=[FAMILY_USER, STRANGER_USER]).consume()
        requests.put(f'{API}/persons/{me}', json={}, headers=H['owner'], timeout=30)  # clear the server cache
        driver.close()
    print(f'\nPictures: {passed}/{passed + len(failures)} passed')
    sys.exit(1 if failures else 0)


def SERVER(url):
    return testenv.SERVER_URL + url


if __name__ == '__main__':
    main()
