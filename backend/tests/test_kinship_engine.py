import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""
Kinship engine against the answer key, on the seeded families (tests/fast_seed_1000.py).

  1. finding relatives: ~60 people x ~70 relations ("FB+", "PPF", "PGC", "EF", "sM", ...)
     must give exactly the people the answer key gives
  2. relating two people: 200 pairs; the code the engine reports must really lead from one to
     the other (checked by the answer key) and be a shortest connection
  3. naming: real pairs come out with the right word in every language (ताऊ, চাচা, பெரியப்பா...)

Talks to Neo4j directly (no backend needed). Runs the seed first if it has not been run.
"""
import random
import sys
import time

from neo4j import GraphDatabase

from kin_oracle import ensure_seed
from services import kinship

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

CODES = ['F', 'M', 'P', 'S', 'D', 'C', 'H', 'W', 'E', 'B', 'Z', 'G', 'B+', 'B-', 'Z+', 'Z-', 'G+', 'G-',
         'hB', 'hZ', 'hG', 'sF', 'sM', 'sP', 'sS', 'sD', 'sB', 'sZ', 'sG',
         'FF', 'FM', 'MF', 'MM', 'PP', 'PF', 'PM', 'FFF', 'FFM', 'MFF', 'MMM', 'PPF', 'PPM', 'PPP', 'PPPP',
         'FB', 'FB+', 'FB-', 'FZ', 'MB', 'MZ', 'MZ+', 'MZ-', 'PB', 'PZ', 'FBW', 'FB+W', 'FZH', 'MBW', 'MZH', 'PZH',
         'PGC', 'FBS', 'FBD', 'MZD', 'MBS', 'PPGC', 'PGCC', 'PPGCC', 'PPB', 'PPZ',
         'GS', 'GD', 'BS', 'ZD', 'GC', 'GCC', 'CS', 'CD', 'CC', 'CCC', 'SW', 'DH', 'CE',
         'EF', 'EM', 'EB', 'EZ', 'EG', 'BW', 'ZH', 'GE', 'EGE', 'EGC', 'WB', 'HZ', 'EPP']

# code -> {language: word}; the first word in each table, written out here so a table edit is noticed
EXPECT = {
    'FB+': {'en': 'paternal uncle', 'hi': 'ताऊ', 'hi-Latn': 'tau', 'mr': 'काका', 'bn': 'জেঠু', 'ta': 'பெரியப்பா',
            'te': 'పెదనాన్న', 'gu': 'કાકા', 'pa': 'ਤਾਇਆ'},
    'FB-': {'en': 'paternal uncle', 'hi': 'चाचा', 'hi-Latn': 'chacha', 'mr': 'काका', 'bn': 'কাকা', 'ta': 'சித்தப்பா',
            'te': 'బాబాయ్', 'gu': 'કાકા', 'pa': 'ਚਾਚਾ'},
    'MB': {'en': 'maternal uncle', 'hi': 'मामा', 'hi-Latn': 'mama', 'mr': 'मामा', 'bn': 'মামা', 'ta': 'மாமா',
           'te': 'మామయ్య', 'gu': 'મામા', 'pa': 'ਮਾਮਾ'},
    'FZ': {'en': 'paternal aunt', 'hi': 'बुआ', 'hi-Latn': 'bua', 'mr': 'आत्या', 'bn': 'পিসি', 'ta': 'அத்தை',
           'te': 'అత్తయ్య', 'gu': 'ફોઈ', 'pa': 'ਭੂਆ'},
    'MZ': {'en': 'maternal aunt', 'hi': 'मौसी', 'hi-Latn': 'mausi', 'mr': 'मावशी', 'bn': 'মাসি', 'gu': 'માસી', 'pa': 'ਮਾਸੀ'},
    'MZH': {'hi': 'मौसा', 'hi-Latn': 'mausa', 'bn': 'মেসোমশাই', 'gu': 'માસા', 'pa': 'ਮਾਸੜ'},
    'FZH': {'hi': 'फूफा', 'hi-Latn': 'phupha', 'bn': 'পিসেমশাই', 'ta': 'மாமா', 'te': 'మామయ్య', 'gu': 'ફુવા', 'pa': 'ਫੁੱਫੜ'},
    'MBW': {'hi': 'मामी', 'mr': 'मामी', 'bn': 'মামি', 'ta': 'மாமி', 'gu': 'મામી', 'pa': 'ਮਾਮੀ'},
    'FF': {'en': 'paternal grandfather', 'hi': 'दादा', 'hi-Latn': 'dada', 'mr': 'आजोबा', 'bn': 'ঠাকুরদা',
           'ta': 'தாத்தா', 'te': 'తాతయ్య', 'gu': 'દાદા', 'pa': 'ਦਾਦਾ'},
    'FM': {'en': 'paternal grandmother', 'hi': 'दादी', 'mr': 'आजी', 'bn': 'ঠাকুমা', 'ta': 'பாட்டி', 'te': 'నానమ్మ',
           'gu': 'દાદી', 'pa': 'ਦਾਦੀ'},
    'MF': {'en': 'maternal grandfather', 'hi': 'नाना', 'hi-Latn': 'nana', 'mr': 'आजोबा', 'bn': 'দাদু', 'gu': 'નાના', 'pa': 'ਨਾਨਾ'},
    'MM': {'en': 'maternal grandmother', 'hi': 'नानी', 'mr': 'आजी', 'bn': 'দিদিমা', 'te': 'అమ్మమ్మ', 'gu': 'નાની', 'pa': 'ਨਾਨੀ'},
    'FFF': {'en': 'paternal great-grandfather', 'hi': 'परदादा', 'hi-Latn': 'pardada', 'mr': 'पणजोबा'},
    'MFF': {'en': 'maternal great-grandfather', 'hi': 'परनाना', 'mr': 'पणजोबा'},
    'FBS': {'en': 'paternal first cousin', 'hi': 'चचेरे भाई', 'hi-Latn': 'chachera bhai'},
    'MBD': {'en': 'maternal first cousin', 'hi': 'ममेरी बहन', 'hi-Latn': 'mameri behen'},
    'MZS': {'hi': 'मौसेरे भाई'},
    'FFB': {'en': 'paternal great-uncle', 'hi': 'दादा का भाई', 'hi-Latn': 'dada ka bhai'},
    'WF': {'en': 'father-in-law', 'hi': 'ससुर', 'mr': 'सासरे', 'bn': 'শ্বশুর', 'ta': 'மாமனார்', 'te': 'మామగారు', 'gu': 'સસરા', 'pa': 'ਸਹੁਰਾ'},
    'HM': {'en': 'mother-in-law', 'hi': 'सास', 'mr': 'सासू', 'bn': 'শাশুড়ি', 'ta': 'மாமியார்', 'te': 'అత్తగారు', 'gu': 'સાસુ', 'pa': 'ਸੱਸ'},
    'SW': {'en': 'daughter-in-law', 'hi': 'बहू', 'mr': 'सून', 'bn': 'বৌমা', 'ta': 'மருமகள்', 'te': 'కోడలు', 'gu': 'વહુ', 'pa': 'ਨੂੰਹ'},
    'DH': {'en': 'son-in-law', 'hi': 'दामाद', 'mr': 'जावई', 'bn': 'জামাই', 'ta': 'மருமகன்', 'te': 'అల్లుడు', 'gu': 'જમાઈ', 'pa': 'ਜਵਾਈ'},
    'WB': {'en': 'brother-in-law', 'hi': 'साला', 'gu': 'સાળો', 'pa': 'ਸਾਲਾ'},
    'BS': {'en': 'nephew', 'hi': 'भतीजा', 'mr': 'पुतण्या', 'bn': 'ভাইপো', 'gu': 'ભત્રીજો', 'pa': 'ਭਤੀਜਾ'},
    'ZD': {'en': 'niece', 'hi': 'भांजी', 'mr': 'भाची', 'bn': 'ভাগ্নী', 'pa': 'ਭਾਣਜੀ'},
    'SS': {'en': 'grandson', 'hi': 'पोता', 'pa': 'ਪੋਤਾ', 'gu': 'પૌત્ર'},
    'DD': {'en': 'granddaughter', 'hi': 'नातिन', 'pa': 'ਦੋਹਤੀ', 'gu': 'દોહિત્રી'},
    'B+': {'en': 'elder brother', 'hi': 'बड़े भाई', 'hi-Latn': 'bhaiya', 'mr': 'दादा', 'bn': 'দাদা', 'ta': 'அண்ணன்',
           'te': 'అన్నయ్య', 'gu': 'મોટાભાઈ', 'pa': 'ਵੱਡਾ ਭਰਾ'},
    'Z-': {'en': 'younger sister', 'hi': 'छोटी बहन', 'ta': 'தங்கை', 'te': 'చెల్లెలు', 'bn': 'ছোট বোন'},
    'B+W': {'en': 'sister-in-law', 'hi': 'भाभी', 'bn': 'বৌদি', 'ta': 'அண்ணி', 'te': 'వదిన'},
}

failures = []
passed = 0


def check(name, ok, detail=''):
    global passed
    if ok:
        passed += 1
    else:
        failures.append(f'{name}: {detail}')
        print(f'  FAIL {name}\n       {detail}')


def main():
    oracle = ensure_seed(testenv.DATABASE)
    driver = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD))
    rng = random.Random(1)
    people = sorted(oracle.people)
    print(f'Seed: {len(people)} people; account person {oracle.name(oracle.me)}')

    # 1. finding relatives ----------------------------------------------------------
    anchors = [oracle.me] + rng.sample(people, 59)
    t0, checked, non_empty = time.time(), 0, 0
    for a in anchors:
        g = kinship.KinGraph(driver, testenv.DATABASE)
        for code in CODES:
            got = {r['id'] for r in g.resolve(a, kinship.parse_code(code))}
            want = oracle.resolve(a, code)
            checked += 1
            non_empty += bool(want)
            if got != want:
                check(f'find {code} for {oracle.name(a)}', False,
                      f'missing {[oracle.name(x) for x in want - got][:4]}, extra {[oracle.name(x) for x in got - want][:4]}')
            else:
                check('find', True)
    print(f'1. finding relatives: {checked} questions ({non_empty} with answers) in {time.time() - t0:.1f}s')

    # 2. relating two people ----------------------------------------------------------
    t0, pairs = time.time(), 0
    for _ in range(200):
        a = rng.choice(people)
        near = [x for x, d in oracle.within(a, 7).items() if d >= 1]
        if not near:
            continue
        b = rng.choice(near)
        g = kinship.KinGraph(driver, testenv.DATABASE)
        tokens = g.relate(a, b)
        pairs += 1
        if tokens is None:
            check(f'relate {oracle.name(a)} -> {oracle.name(b)}', False, 'no connection found')
            continue
        code = ''.join(tokens)
        hops = sum(2 if t.lstrip('hs')[0] in 'BZG' else 1 for t in tokens)
        check(f'relate {oracle.name(a)} -> {oracle.name(b)} is shortest ({code})',
              hops == oracle.distance(a, b), f'{hops} links, shortest is {oracle.distance(a, b)}')
        # a former spouse at the end ("uncle's ex-wife") is reached only when earlier marriages count
        check(f'relate {oracle.name(a)} -> {oracle.name(b)} leads there ({code})',
              b in oracle.resolve(a, code) or b in oracle.resolve(a, code, exes=True),
              f'{code} from {oracle.name(a)} does not reach {oracle.name(b)}')
        for lang in ['en', 'hi', 'hi-Latn', 'mr', 'bn', 'ta', 'te', 'gu', 'pa']:
            word = kinship.name(tokens, lang)
            check(f'name {code} in {lang}', bool(word and word.strip()), repr(word))
    print(f'2. relating two people: {pairs} pairs in {time.time() - t0:.1f}s')

    # 3. naming real relations in every language ----------------------------------------
    t0, found_codes = time.time(), []
    g = kinship.KinGraph(driver, testenv.DATABASE)
    plain = lambda toks: ''.join(t.rstrip('+-') if not code.endswith(('+', '-')) and '+' not in code and '-' not in code
                                 else t for t in toks)
    for code, words in EXPECT.items():
        example = None
        for a in [oracle.me] + rng.sample(people, 300):
            for b in sorted(oracle.resolve(a, code)):
                tokens = g.relate(a, b) or []
                if plain(tokens) == code:
                    example = (a, b, tokens)
                    break
            if example:
                break
        if not example:
            print(f'   (no {code} pair found; skipped)')
            continue
        found_codes.append(code)
        a, b, tokens = example
        if not any(t.endswith(('+', '-')) for t in kinship.tokens_of(code)):
            tokens = [t.rstrip('+-') for t in tokens]  # check the word for the relation as asked
        for lang, want in words.items():
            got = kinship.name(tokens, lang)
            ok = got == want or (lang == 'en' and got.startswith(want))
            check(f'{code} in {lang}', ok, f'{oracle.name(b)} to {oracle.name(a)} ({"".join(tokens)}): got {got!r}, want {want!r}')
    print(f'3. naming: {len(found_codes)}/{len(EXPECT)} relations found in the seed, '
          f'checked in up to 9 languages ({time.time() - t0:.1f}s)')
    check('most relations have an example in the seed', len(found_codes) >= len(EXPECT) - 4,
          f'only {found_codes}')

    driver.close()
    print(f'\nKinship engine: {passed}/{passed + len(failures)} passed')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
