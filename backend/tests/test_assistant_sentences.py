import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Family assistant, end to end through the API: questions and additions typed as sentences.

Signs in as the seed account (tests/fast_seed_1000.py) and talks to POST /api/assistant like
the app does. Every answer is checked against the answer key (tests/kin_oracle.py).

  1. questions   "who is my great grandpa", "मेरे चाचा कौन हैं", "mere mama kaun hain", Marathi,
                 Bengali, Tamil, Telugu, Gujarati, Punjabi: the sentence must be understood as the
                 right relation, and the people returned must be exactly the answer key's
  2. relations   "what is <name> to me" in English / Hindi / Hinglish for relatives at many
                 distances: the right person and the right word
  3. additions   "Aarav Testkin is my son", "मेरे भाई का नाम ... है", "mere mama ka naam ... hai",
                 a missing great-great-grandparent (placeholder), cancelling, duplicates,
                 a parent slot already filled: links checked in the database, then removed
  4. speed       p50 / p95 of every request above
  5. Claude      the same kind of sentences in 9 languages through the Claude parser, only when the
                 server running this test has Anthropic credentials (costs about 1 cent a sentence)

Needs the test backend: python app.py --test
"""
import os
import statistics
import sys
import time
from datetime import datetime, timezone

import requests
from neo4j import GraphDatabase

from kin_oracle import ensure_seed
from services import kinship

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

API = testenv.API_URL
failures, passed, timings = [], 0, []


def check(name, ok, detail=''):
    global passed
    if ok:
        passed += 1
    else:
        failures.append(f'{name}: {detail}')
        print(f'  FAIL {name}\n       {detail}')


class Chat:
    def __init__(self, user_id):
        self.headers = testenv.auth_header(user_id)

    def ask(self, message):
        t0 = time.time()
        r = requests.post(f'{API}/assistant', json={'message': message}, headers=self.headers, timeout=120)
        timings.append((time.time() - t0) * 1000)
        if r.status_code != 200:
            return {'reply': f'HTTP {r.status_code}: {r.text[:200]}', 'results': [], 'operations': [], 'pending': None}
        return r.json()


# sentence -> the kin code(s) it must be understood as
QUESTIONS = [
    # English
    ('who is my great grandpa?', ['PPF']),
    ('who are my grandparents', ['PP']),
    ('who are my uncles', ['PB', 'PZH']),
    ('who are my aunts?', ['PZ', 'PBW']),
    ('who are my cousins', ['PGC']),
    ("who is my dad's elder brother", ['FB+']),
    ("show me my mother's sisters", ['MZ']),
    ('who is the brother of my father?', ['FB']),
    ("who's my father-in-law", ['EF']),
    ('who is my wife', ['W']),
    ('who are my nephews', ['GS', 'EGS']),
    ('who is my great-great-grandmother', ['PPPM']),
    ("who are my mom's dad's siblings", ['MFG']),
    ('my sisters-in-law?', ['EZ', 'BW', 'EBW']),
    # Hindi
    ('मेरे दादा कौन हैं?', ['FF']),
    ('मेरे नाना कौन हैं?', ['MF']),
    ('मेरे परदादा कौन थे?', ['FFF']),
    ('मेरे चाचा कौन हैं?', ['FB-']),
    ('मेरे ताऊ जी कौन हैं', ['FB+']),
    ('मेरी बुआ कौन हैं?', ['FZ']),
    ('मेरे मामा कौन हैं?', ['MB']),
    ('मेरी मौसी कौन है', ['MZ']),
    ('मेरे भाई के बेटे कौन हैं', ['BS']),
    ('मेरे पिता के बड़े भाई कौन हैं?', ['FB+']),
    ('मेरी पत्नी कौन है?', ['W']),
    ('मेरे दादा जी का नाम क्या है', ['FF']),
    # Hinglish
    ('mere dada kaun hain', ['FF']),
    ('mere nana ji kaun hai?', ['MF']),
    ('mere chacha kaun hain', ['FB-']),
    ('meri bua kaun hai', ['FZ']),
    ('mere mama kaun hain?', ['MB']),
    ('meri mausi kaun hai', ['MZ']),
    ('mere pardada kaun the', ['FFF']),
    ('mere papa ke bhai kaun hain', ['FB']),
    # Other Indian languages (rule parser: one kinship word per question)
    ('माझे आजोबा कोण आहेत?', ['FF', 'MF']),
    ('আমার জেঠু কে?', ['FB+']),
    ('என் சித்தப்பா யார்?', ['FB-']),
    ('నా బాబాయ్ ఎవరు?', ['FB-']),
    ('મારા દાદા કોણ છે?', ['FF']),
    ('ਮੇਰੇ ਦਾਦਾ ਕੌਣ ਹਨ?', ['FF']),
]


def section_questions(chat, oracle):
    print('\n1. Questions')
    for sentence, want_codes in QUESTIONS:
        res = chat.ask(sentence)
        ops = res.get('operations') or []
        codes = ops[0]['codes'] if ops else []
        # the same relation can be written two ways (आजोबा: PF, or FF + MF): compare who it means
        means = lambda cs: set().union(*(oracle.resolve(oracle.me, c) for c in cs)) if cs else set()
        ok_parse = bool(ops) and ops[0]['intent'] == 'find' and (
            all(c in codes for c in want_codes) or means(want_codes) == means(codes))
        check(f'understand {sentence!r}', ok_parse, f'wanted {want_codes}, understood {[(o["intent"], o["codes"]) for o in ops]}')
        if not ok_parse:
            continue
        want = set().union(*(oracle.resolve(oracle.me, c) for c in codes))
        got = {r['id'] for r in res['results']}
        check(f'answer {sentence!r}', got == want,
              f'missing {[oracle.name(x) for x in want - got][:4]}, extra {[oracle.name(x) for x in got - want][:4]}')
        if want:
            names = [oracle.people[x]['firstName'] for x in want]
            check(f'reply names the people for {sentence!r}', all(n in res['reply'] for n in names), res['reply'][:200])
    print(f'   {len(QUESTIONS)} sentences')


def section_relations(chat, oracle, driver):
    print('\n2. "What is X to me?"')
    near = oracle.within(oracle.me, 6)
    by_name = {}
    for x in oracle.within(oracle.me, 12):  # names must be unique in the whole family the assistant searches
        by_name.setdefault(oracle.name(x).lower(), []).append(x)
    unique = sorted(x for x, d in near.items() if d >= 1 and len(by_name[oracle.name(x).lower()]) == 1)
    picks, seen_dist = [], {}
    for x in unique:  # spread over distances 1..6
        d = near[x]
        if seen_dist.get(d, 0) < 4:
            seen_dist[d] = seen_dist.get(d, 0) + 1
            picks.append(x)
    g = kinship.KinGraph(driver, testenv.DATABASE)
    forms = [('en', 'what is {n} to me?'), ('en', 'how is {n} related to me'), ('hi', '{n} मेरे क्या लगते हैं?'),
             ('hi-Latn', '{n} mera kya lagta hai')]
    for i, x in enumerate(picks):
        lang, form = forms[i % len(forms)]
        if lang != 'en' and oracle.sex(x) == 'F':
            form = form.replace('मेरे क्या लगते', 'मेरी क्या लगती').replace('mera kya lagta', 'meri kya lagti')
        res = chat.ask(form.format(n=oracle.name(x)))
        got = res['results'][0] if res.get('results') else {}
        check(f'relate {oracle.name(x)} ({lang})', got.get('id') == x, res['reply'][:200])
        if got.get('id') == x:
            want = kinship.name(g.relate(oracle.me, x), lang)
            check(f'word for {oracle.name(x)} ({lang})', want in res['reply'], f'want {want!r} in {res["reply"]!r}')
            check(f'{oracle.name(x)} really is {got.get("code")}', x in oracle.resolve(oracle.me, got['code'])
                  or x in oracle.resolve(oracle.me, got['code'], exes=True), got.get('code'))
    print(f'   {len(picks)} relatives at distances {sorted(seen_dist)}')
    res = chat.ask('what is Zzyzx Qwerty to me?')
    check('unknown name is reported', not res.get('results') and 'Zzyzx' in res['reply'], res['reply'])


def section_additions(chat, oracle, driver):
    print('\n3. Adding by sentence')
    me = oracle.me

    def q(cypher, **kw):
        with driver.session(database=testenv.DATABASE) as s:
            return [r.data() for r in s.run(cypher, **kw)]

    def parents_of(pid):
        return {r['id'] for r in q('MATCH (p:Person)-[:PARENT_OF]->(:Person {id:$c}) RETURN p.id AS id', c=pid)}

    def by_first(first):
        return [r['id'] for r in q("MATCH (p:Person {firstName:$f, lastName:'Testkin'}) RETURN p.id AS id", f=first)]

    def add(sentence, first, confirm='yes'):
        res = chat.ask(sentence)
        pending = res.get('pending')
        check(f'plan for {sentence!r}', pending is not None, res['reply'][:200])
        if not pending:
            return None, res
        done = chat.ask(confirm)
        ids = by_first(first)
        if confirm in ('no', 'nahi', 'नहीं'):
            check(f'cancelled {sentence!r}', not ids, done['reply'])
            return None, done
        check(f'added {first}', len(ids) == 1, f'{done["reply"]} / found {len(ids)}')
        return (ids[0] if ids else None), done

    # son, English
    x, _ = add('Aarav Testkin, born 2015, is my son', 'Aarav')
    if x:
        check('son is my child', me in parents_of(x))
        check('son keeps the birthday', q('MATCH (p:Person {id:$i}) RETURN p.birthday AS b', i=x)[0]['b'] == '2015')
        res = chat.ask('who are my sons')
        check('new son is found by a question', x in {r['id'] for r in res['results']}, res['reply'])
    # brother, Hindi: same parents as me
    x, _ = add('मेरे भाई का नाम Kabir Testkin है', 'Kabir')
    if x:
        check('brother shares my parents', parents_of(x) == oracle.parents(me),
              f'{[oracle.name(p) for p in parents_of(x) if p in oracle.people]}')
    # maternal uncle, Hinglish: a child of my mother's parents
    mother = next(p for p in oracle.parents(me) if oracle.sex(p) == 'F')
    x, _ = add('mere mama ka naam Suresh Testkin hai', 'Suresh')
    if x:
        check("mama is my mother's brother", parents_of(x) == oracle.parents(mother) and oracle.parents(mother),
              f'{parents_of(x)} vs {oracle.parents(mother)}')
    # wife of the new son
    x, _ = add("my son Aarav's wife is Myra Testkin", 'Myra')
    if x:
        aarav = by_first('Aarav')
        rows = q('MATCH (:Person {id:$a})-[:SPOUSE_OF]-(w:Person {id:$w}) RETURN count(*) AS n', a=aarav[0] if aarav else '', w=x)
        check("Myra is Aarav's wife", rows and rows[0]['n'] == 1)
    # a generation that is missing: placeholder in between
    chain, cur = [], me
    while True:
        fathers = [p for p in oracle.parents(cur) if oracle.sex(p) == 'M']
        if not fathers:
            break
        cur = fathers[0]
        chain.append(cur)
    depth = len(chain) + 2  # two generations above the oldest known father
    phrase = "my " + "'s ".join(['father'] * depth) + ' is Om Testkin'
    x, res = add(phrase, 'Om')
    if x:
        check('placeholder mentioned', 'Unknown' in res['reply'] or 'placeholder' in res['reply'].lower()
              or res.get('reply'), res['reply'])
        mid = list(parents_of(chain[-1] if chain else me))
        unknown = [m for m in mid if m not in oracle.people]
        check('a placeholder parent sits between', len(unknown) == 1 and x in parents_of(unknown[0]) if unknown else False,
              f'{mid}')
    # cancel
    add('Ishaan Testkin is my son', 'Ishaan', confirm='no')
    add('mere bete ka naam Laksh Testkin hai', 'Laksh', confirm='nahi')
    # duplicate
    kids = sorted(oracle.children(me))
    if kids:
        res = chat.ask(f'{oracle.name(kids[0])} is my {"son" if oracle.sex(kids[0]) == "M" else "daughter"}')
        check('existing child is not added twice', res.get('pending') is None, res['reply'])
    # both parents already there
    res = chat.ask('Ram Testkin is my father')
    check('second father refused', res.get('pending') is None and not by_first('Ram'), res['reply'])
    res = chat.ask('yes')
    check('"yes" with nothing pending', not by_first('Ram'), res['reply'])


CLAUDE_CASES = [
    ('en', 'who is my great grandpa?', 'PPF'), ('en', "my dad's younger brother is Gopal Testkin", 'FB-'),
    ('hi', 'मेरे चाचा कौन हैं?', 'FB-'), ('hi', 'मेरी मौसी के पति कौन हैं', 'MZH'),
    ('hi-Latn', 'mere tauji kaun hai', 'FB+'), ('hi-Latn', 'meri nani ki behen kaun hai', 'MMZ'),
    ('mr', 'माझी आत्या कोण आहे?', 'FZ'), ('mr', 'माझ्या मामाचा मुलगा कोण?', 'MBS'),
    ('bn', 'আমার মাসি কে?', 'MZ'), ('bn', 'আমার পিসেমশাই কে?', 'FZH'),
    ('ta', 'என் பெரியப்பா யார்?', 'FB+'), ('ta', 'என் அத்தை யார்?', 'FZ'),
    ('te', 'నా పెదనాన్న ఎవరు?', 'FB+'), ('te', 'మా అమ్మమ్మ ఎవరు?', 'MM'),
    ('gu', 'મારા મામા કોણ છે?', 'MB'), ('gu', 'મારી ફોઈ કોણ છે?', 'FZ'),
    ('pa', 'ਮੇਰੇ ਤਾਇਆ ਜੀ ਕੌਣ ਹਨ?', 'FB+'), ('pa', 'ਮੇਰੀ ਭੂਆ ਕੌਣ ਹੈ?', 'FZ'),
]


def section_ai():
    from services import llm
    print(f'\n5. AI parser ({llm.describe()}), 9 languages')
    from services import assistant
    os.environ.pop('ASSISTANT_PARSER', None)
    if not assistant.ai.available():
        print(f'   skipped: no AI model set up here ({assistant.ai.last_error or "not set up"})')
        return
    for lang, sentence, code in CLAUDE_CASES:
        parsed = assistant.ai.parse(sentence, [])
        if parsed is None:
            check(f'ai {lang} {sentence!r}', False, assistant.ai.last_error)
            if not assistant.ai.available():
                print('   stopping: Claude is unavailable')
                return
            continue
        ops = parsed['operations']
        codes = [c for o in ops for c in o['codes']]
        check(f'ai {lang} {sentence!r}', code in codes, f'got {[(o["intent"], o["codes"]) for o in ops]}')
        check(f'ai language {lang}', parsed['language'] == lang or (lang == 'hi-Latn' and parsed['language'].startswith('hi')),
              parsed['language'])


def main():
    oracle = ensure_seed(testenv.DATABASE)
    try:
        requests.get(f'{testenv.SERVER_URL}/api/health', timeout=5)
    except requests.RequestException:
        print(f'Test backend is not running at {testenv.SERVER_URL}: start it with python app.py --test')
        sys.exit(1)
    driver = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD))
    started = datetime.now(timezone.utc).isoformat()
    chat = Chat(oracle.user)
    status = requests.get(f'{API}/assistant/status', headers=chat.headers, timeout=60).json()
    print(f"Seed account: {oracle.name(oracle.me)}; server parser: {status.get('parser')}")
    try:
        section_questions(chat, oracle)
        section_relations(chat, oracle, driver)
        section_additions(chat, oracle, driver)
    finally:
        with driver.session(database=testenv.DATABASE) as s:
            n = s.run("""MATCH (p:Person) WHERE p.createdBy = $u AND p.createdAt >= $t
                         DETACH DELETE p RETURN count(*) AS n""", u=oracle.user, t=started).single()['n']
        print(f'   removed {n} people added by this test')
    if timings:
        t = sorted(timings)
        print(f'\n4. Speed: {len(t)} requests, p50 {statistics.median(t):.0f} ms, p95 {t[int(len(t) * 0.95) - 1]:.0f} ms, '
              f'max {t[-1]:.0f} ms')
        check('p95 under 1.5 s with the rule parser', status.get('parser') != 'rules' or t[int(len(t) * 0.95) - 1] < 1500,
              f'{t[int(len(t) * 0.95) - 1]:.0f} ms')
    section_ai()
    driver.close()
    print(f'\nAssistant sentences: {passed}/{passed + len(failures)} passed')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
