"""
Family assistant: ask about relatives, add them and correct the tree in plain sentences, in any language.

    "who is my great-grandfather?"          -> find  PPF
    "मेरे चाचा कौन हैं?"                       -> find  FB-
    "what is Priya to me?"                  -> relate
    "my dad's brother is Ramesh Dube"       -> add   FB  (shown first, written after "yes")
    "Mohan's mom should be Sita Devi"  -> change: link / unlink / delete_person / update (also after "yes";
                                               corrections need the AI model, the rule-based parser only asks and adds)

Understanding the sentence is the only fuzzy part. The AI model does it when the server has
one set up (services/llm.py: Anthropic, OpenAI, OpenRouter, Gemini, Ollama, ...); otherwise a rule-based parser
handles English, Hindi and Hinglish. Either way the parse is just kin codes and names:
every answer comes from services/kinship.py walking the real graph.
"""
import json
import logging
import os
import re
import threading
import time
import uuid
from itertools import product
from typing import Dict, List, Optional

from services import cache, kin_terms, kinship, llm, visibility
from services.kinship import KinGraph, display_name, name_score, parse_code

log = logging.getLogger(__name__)

PLAN_TTL = 15 * 60

# ============================================================================
# Parse result: {'language', 'operations': [op], 'clarification', 'parser'}
#   op = {'intent': find|relate|add|change|confirm|cancel|help,
#         'anchor': name or None (None = the user), 'codes': [kin codes, alternatives],
#         'hints': {step index: name}, 'target': name or None,
#         'new_person': {firstName, lastName, sex, birthday} or None, 'term': the word used,
#         'change' (change only): {'action': link|unlink|delete_person|update, 'person', 'other',
#                                  'relation': parent|child|spouse|None, 'replace': bool, 'fields': {...}}}
# Additions and changes are never made straight away: they become one plan that waits for "yes".
# ============================================================================


def _op(intent, anchor=None, codes=None, hints=None, target=None, new_person=None, term=None):
    return {'intent': intent, 'anchor': anchor, 'codes': codes or [], 'hints': hints or {},
            'target': target, 'new_person': new_person, 'term': term}


# ---------------------------------------------------------------------------
# Rule-based parser (offline backup): English, Hindi, Hinglish; finds in the other tables
# ---------------------------------------------------------------------------
_SCRIPTS = [('hi', 'ऀ', 'ॿ'), ('bn', 'ঀ', '৿'), ('pa', '਀', '੿'),
            ('gu', '઀', '૿'), ('ta', '஀', '௿'), ('te', 'ఀ', '౿')]
_HINGLISH_MARKERS = {'mera', 'mere', 'meri', 'kaun', 'kya', 'hai', 'hain', 'ka', 'ki', 'ke', 'naam',
                     'lagta', 'lagti', 'lagte', 'kon', 'koun', 'batao', 'jodo', 'haan'}
_MARATHI_MARKERS = ('माझे', 'माझा', 'माझी', 'माझ्या', 'आहेत', 'आहे', 'कोण')


def detect_language(text: str) -> str:
    counts = {}
    for ch in text:
        for lang, lo, hi in _SCRIPTS:
            if lo <= ch <= hi:
                counts[lang] = counts.get(lang, 0) + 1
    if counts:
        lang = max(counts, key=counts.get)
        if lang == 'hi' and any(m in text for m in ('माझे', 'माझा', 'माझी', 'माझ्या', 'आहेत')):
            return 'mr'
        return lang
    words = set(re.findall(r"[a-z]+", text.lower()))
    if len(words & _HINGLISH_MARKERS) >= 2 or words & {'kaun', 'lagta', 'lagti', 'lagte', 'naam'}:
        return 'hi-Latn'
    return 'en'


def _reverse(table: Dict[str, List[str]], extra: Optional[Dict[str, List[str]]] = None) -> Dict[str, List[str]]:
    rev: Dict[str, List[str]] = {}
    for code, words in table.items():
        for w in words:
            rev.setdefault(w.lower(), [])
            if code not in rev[w.lower()]:
                rev[w.lower()].append(code)
    for w, codes in (extra or {}).items():
        rev[w.lower()] = list(codes)
    return rev


LEXICON = {'en': _reverse(kin_terms.EN, kin_terms.EN_ALTERNATIVES)}
for _lang, _table in kin_terms.TERMS.items():
    LEXICON[_lang] = _reverse(_table)
# Display-only entries like "चाचा या ताऊ" are not words people type
for _lex in LEXICON.values():
    for _k in [k for k in _lex if ' या ' in k or ' ya ' in k]:
        del _lex[_k]

YES = {'yes', 'y', 'yeah', 'yep', 'yup', 'ok', 'okay', 'sure', 'confirm', 'do it', 'go ahead', 'add it',
       'हाँ', 'हां', 'जी हाँ', 'जी हां', 'ठीक है', 'जोड़ो', 'जोड़ दो', 'हो', 'होय', 'हाँ जी',
       'haan', 'han', 'ha', 'haa', 'haan ji', 'ji haan', 'theek hai', 'thik hai', 'jodo', 'jod do', 'kar do',
       'হ্যাঁ', 'ஆம்', 'అవును', 'હા', 'ਹਾਂ'}
NO = {'no', 'n', 'nope', 'cancel', "don't", 'dont', 'stop', 'never mind', 'nevermind',
      'नहीं', 'नही', 'मत', 'रहने दो', 'nahi', 'nahin', 'na', 'mat', 'rehne do', 'rahne do',
      'না', 'இல்லை', 'వద్దు', 'ના', 'ਨਹੀਂ'}


def _clean(text: str) -> str:
    t = re.sub(r'[?!।॥,.;:"“”]+', ' ', text or '')
    t = t.replace('’', "'")
    return re.sub(r'\s+', ' ', t).strip()


def _great_prefix(part: str):
    """'great great grandfather' -> (2, 'grandfather')."""
    n = 0
    m = re.match(r'^((?:great[\s-]*)+)(.*)$', part)
    if m:
        n = len(re.findall(r'great', m.group(1)))
        part = m.group(2).strip()
    m = re.match(r'^(\d+)(?:x|th)?[\s-]*great[\s-]*(.*)$', part)
    if m:
        n = int(m.group(1))
        part = m.group(2).strip()
    return n, part


def _split_hint(part: str, lex) -> tuple:
    """'son aarav' -> ('son', 'aarav'): a relative named right after the kinship word."""
    words = part.split()
    for k in range(len(words) - 1, 0, -1):
        head = ' '.join(words[:k])
        if lex.get(head) or (lex is LEXICON['en'] and lex.get(_great_prefix(head)[1])):
            return head, ' '.join(words[k:])
    return part, None


def _singulars(word: str) -> List[str]:
    """'sisters-in-law' -> 'sister-in-law', 'children' -> 'child', 'nieces' -> 'niece'."""
    out = []
    if 's-in-law' in word:
        out.append(word.replace('s-in-law', '-in-law', 1))
    for plural, single in (('children', 'child'), ('wives', 'wife'), ('ies', 'y'), ('es', 'e'), ('s', '')):
        if word.endswith(plural):
            out.append(word[: -len(plural)] + single)
    return out


def _chain_codes(parts: List[str], lang: str, hints: Optional[Dict[int, str]] = None) -> Optional[List[str]]:
    """['father', 'elder brother'] -> ['FB+']. Alternatives multiply out (uncle = PB | PZH).
    A name after a kinship word ("son Aarav") goes into hints, keyed by step index."""
    lex = LEXICON.get(lang, {})
    options = []
    steps_so_far = 0
    for raw in parts:
        part = raw.strip().lower()
        if hints is not None and not lex.get(part) and lang == 'en':
            head, named = _split_hint(part, lex)
            if named:
                part = head
                original = raw.strip()
                hints[-1 - len(options)] = original[len(original) - len(named):]  # fixed up below
        part = re.sub(r'\s*(जी|ji)$', '', part).strip() if lang in ('hi', 'hi-Latn') else part
        greats = 0
        if lang == 'en':
            greats, part = _great_prefix(part)
            part = re.sub(r'^(?:dear|late|beloved|own|real|biological)\s+', '', part)
        codes = lex.get(part)
        if not codes and lang == 'en':
            for single in _singulars(part):
                codes = lex.get(single)
                if codes:
                    break
        if not codes and lang in ('hi', 'hi-Latn'):
            codes = lex.get(re.sub(r'(?:जी|ji)$', '', part).strip())
        if not codes:
            # longest kin word inside the part ("my late grandfather's")
            hits = [w for w in lex if re.search(rf'(?:^|\s){re.escape(w)}$', part)]
            if hits:
                codes = lex[max(hits, key=len)]
        if not codes:
            return None
        if greats:
            grown = []
            for c in codes:
                steps = kinship.tokens_of(c)
                if steps and steps[0][-1:] in ('F', 'M', 'P') and all(t in ('F', 'M', 'P') for t in steps):
                    grown.append('P' * greats + c)  # great-grandfather = parent's grandfather
                elif all(t in ('S', 'D', 'C') for t in steps):
                    grown.append('C' * greats + c)
                elif len(steps) == 2:  # great-uncle = grandparent's brother
                    grown.append('P' * greats + c)
                else:
                    grown.append(c)
            codes = grown
        options.append(codes)
        steps_so_far += len(kinship.tokens_of(codes[0]))
        if hints is not None and -len(options) in hints:
            hints[steps_so_far - 1] = hints.pop(-len(options))
    out = []
    for combo in product(*options):
        code = ''.join(combo)
        try:
            parse_code(code)
        except ValueError:
            continue
        if code not in out:
            out.append(code)
    return out or None


def _sex_from_codes(codes):
    sexes = {kinship.code_sex(c) for c in codes}
    return sexes.pop() if len(sexes) == 1 else None


def _title(name: str) -> str:
    return ' '.join(w[:1].upper() + w[1:] for w in name.split()) if name.isascii() else name


def _new_person(name: str, codes, birthday=None):
    words = name.split()
    return {'firstName': _title(words[0]) if words else '', 'lastName': _title(' '.join(words[1:])) or None,
            'sex': _sex_from_codes(codes), 'birthday': birthday}


_BORN = re.compile(r'\s*(?:,\s*)?(?:who was |was |is )?(?:born|b\.)\s*(?:in|on)?\s*([0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?)\s*$', re.I)
_BORN_HI = re.compile(r'\s*(?:जन्म|janm|janam)\s*([0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?)\s*(?:में|mein|me)?\s*$', re.I)


def _split_born(text):
    for rx in (_BORN, _BORN_HI):
        m = rx.search(text)
        if m:
            return text[:m.start()].strip(), m.group(1)
    return text, None


def parse_rules(message: str) -> dict:
    text = _clean(message)
    lang = detect_language(text)
    low = text.lower()
    result = {'language': lang, 'operations': [], 'clarification': None, 'parser': 'rules'}
    if low in YES:
        result['operations'] = [_op('confirm')]
        return result
    if low in NO:
        result['operations'] = [_op('cancel')]
        return result
    if low in ('help', '?', 'what can you do', 'मदद', 'madad'):
        result['operations'] = [_op('help')]
        return result

    text, born = _split_born(text)
    low = text.lower()
    ops = []
    if lang == 'en':
        ops = _parse_en(text, low, born)
    elif lang in ('hi', 'hi-Latn'):
        ops = _parse_hi(text, lang, born)
    if not ops:
        ops = _parse_any_find(low, lang)
    result['operations'] = ops
    return result


def _chain_en(chain: str) -> List[str]:
    chain = re.sub(r"^(?:the\s+|my\s+)", '', chain.strip(), flags=re.I)
    if ' of ' in chain:  # "brother of my father" -> ["father", "brother"]
        bits = [b for b in re.split(r'\s+of\s+(?:my\s+|the\s+)?', chain) if b]
        return list(reversed(bits))
    return [p for p in re.split(r"'s\s+|s'\s+", chain) if p]


def _parse_en(text: str, low: str, born) -> List[dict]:
    # relate: "what is Priya to me", "how is Priya related to me / to Ravi"
    m = re.match(r"^(?:what|who) (?:is|are) (.+?) to (me|.+)$", low) or \
        re.match(r"^how (?:is|are) (.+?) related to (me|.+)$", low)
    if m and not re.match(r'^(?:my|the) ', m.group(1)):
        target = text[m.start(1):m.end(1)]
        other = text[m.start(2):m.end(2)]
        return [_op('relate', anchor=None if other.lower() == 'me' else other, target=target)]
    # find: "who is/are my X", "who's my X", "show my X", "my X?", "the brother of my father", "who is Raj's wife"
    m = re.match(r"^(?:who(?:'s| is| are| were| was)|show(?: me)?|list|find|tell me(?: about)?|name|"
                 r"what(?:'s| is| are) the names? of)\s+(?:all\s+)?(?:of\s+)?(.+)$", low)
    rest = m.group(1) if m else low
    offset = m.start(1) if m else 0
    if not re.search(r"\s(?:is|are|was|were|as)\s", rest):
        anchor = None
        if rest.startswith('my '):
            chain = rest[3:]
        elif re.search(r'\sof\s+my\s', rest):
            chain = rest
        else:
            mm = re.match(r"^(?:the\s+)?(.+?)'s\s+(.+)$", rest) if m else None
            if not mm:
                chain = None
            else:
                anchor = text[offset + mm.start(1):offset + mm.end(1)]
                chain = mm.group(2)
        hints = {}
        codes = _chain_codes(_chain_en(chain), 'en', hints) if chain else None
        if codes:
            return [_op('find', anchor=anchor, codes=codes, hints=hints, term=chain)]
    # add: "Ramesh is my uncle", "Ramesh is Ravi's son"
    m = re.match(r"^(?:add\s+)?(.+?)\s+(?:is|was|as)\s+my\s+(.+)$", low)
    if m:
        name = text[m.start(1):m.end(1)]
        name, born = _split_born(name) if not born else (name, born)
        hints = {}
        codes = _chain_codes(_chain_en(m.group(2)), 'en', hints)
        if codes and not LEXICON['en'].get(name.lower()):
            return [_op('add', codes=codes, hints=hints, target=name, new_person=_new_person(name, codes, born),
                        term=m.group(2))]
    m = re.match(r"^(?:add\s+)?(.+?)\s+(?:is|was|as)\s+(.+?)'s\s+(.+)$", low)
    if m:
        name, anchor = text[m.start(1):m.end(1)], text[m.start(2):m.end(2)]
        codes = _chain_codes(_chain_en(m.group(3)), 'en')
        if codes:
            return [_op('add', anchor=anchor, codes=codes, target=name, new_person=_new_person(name, codes, born),
                        term=m.group(3))]
    # add: "my father's brother is Ramesh", "my uncle's name is Ramesh"
    m = re.match(r"^my\s+(.+?)(?:'s name|s' name)?\s+(?:is|was|=|called|named)\s+(.+)$", low)
    if m:
        chain, name = m.group(1), text[m.start(2):m.end(2)]
        name = re.sub(r'^(?:named|called)\s+', '', name, flags=re.I)
        name, born = _split_born(name) if not born else (name, born)
        hints = {}
        codes = _chain_codes(_chain_en(chain), 'en', hints)
        if codes:
            return [_op('add', codes=codes, hints=hints, target=name, new_person=_new_person(name, codes, born),
                        term=chain)]
    return []


def _parse_hi(text: str, lang: str, born) -> List[dict]:
    my = r'(?:मेरे|मेरी|मेरा|हमारे|हमारी|हमारा)' if lang == 'hi' else r'(?:mere|meri|mera|humare|hamare|hamari|humari)'
    who = r'(?:कौन|कोन)' if lang == 'hi' else r'(?:kaun|kon|koun)'
    be = r'(?:है|हैं|थे|थी|था)' if lang == 'hi' else r'(?:hai|hain|he|hei|the|thi|tha)'
    poss = r'(?:का|की|के)' if lang == 'hi' else r'(?:ka|ki|ke)'
    name_w = r'(?:नाम)' if lang == 'hi' else r'(?:naam|name)'
    rel = r'(?:क्या लगत[ेीा]|क्या लगते|से रिश्ता|से क्या रिश्ता)' if lang == 'hi' else r'(?:kya lagt[eia]|se rishta|se kya rishta)'
    t = text if lang == 'hi' else text.lower()

    def chain(s):
        return [p for p in re.split(rf'\s+{poss}\s+', s.strip()) if p]

    # relate: "प्रिया मेरी क्या लगती है"
    m = re.match(rf'^(.+?)\s+{my}\s+{rel}(?:\s+{be})?$', t) or re.match(rf'^(.+?)\s+से\s+मेरा\s+क्या\s+रिश्ता(?:\s+{be})?$', t)
    if m:
        return [_op('relate', target=text[m.start(1):m.end(1)])]
    # find: "मेरे चाचा कौन हैं", "मेरे दादा जी का नाम क्या है"
    m = re.match(rf'^{my}\s+(.+?)\s+{who}(?:\s+{be})?$', t) or \
        re.match(rf'^{my}\s+(.+?)\s+{poss}\s+{name_w}\s+(?:क्या|kya)(?:\s+{be})?$', t) or \
        re.match(rf'^{who}\s+{be}\s+{my}\s+(.+)$', t)
    if m:
        codes = _chain_codes(chain(m.group(1)), lang)
        if codes:
            return [_op('find', codes=codes, term=m.group(1))]
    # add: "मेरे चाचा का नाम रमेश है"
    m = re.match(rf'^{my}\s+(.+?)\s+{poss}\s+{name_w}\s+(.+?)(?:\s+{be})?$', t)
    if m:
        codes = _chain_codes(chain(m.group(1)), lang)
        if codes:
            name = text[m.start(2):m.end(2)]
            return [_op('add', codes=codes, target=name, new_person=_new_person(name, codes, born), term=m.group(1))]
    # add: "रमेश मेरे चाचा हैं"
    m = re.match(rf'^(.+?)\s+{my}\s+(.+?)(?:\s+{be})$', t)
    if m:
        codes = _chain_codes(chain(m.group(2)), lang)
        if codes:
            name = text[m.start(1):m.end(1)]
            return [_op('add', codes=codes, target=name, new_person=_new_person(name, codes, born), term=m.group(2))]
    return []


def _parse_any_find(low: str, lang: str) -> List[dict]:
    """Any language with a table: a sentence that names one kin word is a question about it."""
    lex = LEXICON.get(lang) or LEXICON['en']
    hits = [w for w in lex if re.search(rf'(?:^|\s){re.escape(w)}(?:\s|$|[^\w\s])', low)
            or (lang not in ('en', 'hi-Latn') and w in low)]
    if not hits:
        return []
    word = max(hits, key=len)
    return [_op('find', codes=lex[word], term=word)]


# ---------------------------------------------------------------------------
# AI parser (any provider, services/llm.py)
# ---------------------------------------------------------------------------
def _glossary() -> str:
    lines = []
    codes = sorted({c for t in kin_terms.TERMS.values() for c in t} | set(kin_terms.EN),
                   key=lambda c: (len(c), c))
    for code in codes:
        words = [f'en: {", ".join(kin_terms.EN[code][:3])}'] if code in kin_terms.EN else []
        for lang, table in kin_terms.TERMS.items():
            if code in table:
                words.append(f'{lang}: {", ".join(table[code][:3])}')
        lines.append(f'{code:6} {" | ".join(words)}')
    return '\n'.join(lines)


SYSTEM_PROMPT = f"""You read messages people type into a family-tree app and turn each into structured operations.
People write in any language or script (English, Hindi, Hinglish, Marathi, Bengali, Tamil, Telugu, Gujarati,
Punjabi, Spanish, ...), with typos, nicknames for relatives, and casual phrasing. You only interpret the words;
the app looks everything up in the real tree, so never guess who someone is.

## Kin codes
A relation is a chain of steps starting from the person it is about (usually "me", the writer):
  F father  M mother  P parent (either)
  S son     D daughter C child (either)
  H husband W wife     E spouse (either)
  B brother Z sister   G sibling (either)
  "+" after B/Z/G = elder than the person before; "-" = younger
  prefix "h" on B/Z/G = half sibling; prefix "s" = step relative (sF stepfather, sM stepmother, sS stepson, sB stepbrother)
Examples: FB+ father's elder brother; MZH mother's sister's husband; PPF great-grandfather on any side;
FFM father's father's mother; PGC cousin (parent's sibling's child); EF father-in-law; BW brother's wife; ZH sister's husband.

Rules:
- Build the chain left to right from the writer: "my father's sister's son" = FZS; "brother of my mother" = MB.
- Use exactly what the words say. If the word fixes a side, sex or age, encode it (Hindi चाचा = FB-, ताऊ = FB+, मामा = MB,
  बुआ = FZ, मौसा = MZH; Tamil சித்தப்பா = FB-; Bengali জেঠু = FB+). If it does not, leave it open
  ("grandfather" = PF, "cousin" = PGC, "sibling" = G). Never add + or - unless the word itself means elder/younger.
- A word with several meanings gets every reading as an alternative code, most likely first:
  English "uncle" = ["PB", "PZH"], "aunt" = ["PZ", "PBW"], "nephew" = ["GS", "EGS"], "brother-in-law" = ["EB", "ZH", "EZH"].
- "great-" adds one generation: great-grandfather = PPF, great-great-grandmother = PPPM, great-uncle = PPB.
- Honorifics and affection (जी, ji, saab, dear, late) do not change the relation.

## Operations
- find: list relatives. anchor_name = whose relatives (null for the writer). codes = the relation.
  "who is my great grandpa" -> find, codes ["PPF"]. "who is Raj's wife" -> find, anchor_name "Raj", codes ["W"].
  "how many cousins do I have" -> find, codes ["PGC"].
- relate: how a named person is related. target_name = that person; anchor_name = who it is relative to (null = the writer).
  "what is Priya to me" -> relate, target_name "Priya". "how is Ramesh related to Sita" -> relate, target_name "Ramesh", anchor_name "Sita".
- add: put a new relative in the tree. codes = where the new person goes, relative to anchor_name (null = the writer).
  new_person = their details: first_name, last_name (null if not given), sex "M"/"F" (from the name or the kin word, null if unsure),
  birthday ("1960", "1960-05", "1960-05-12", or null).
  "my dad's brother is Ramesh Dube" -> add, codes ["FB"], new_person Ramesh / Dube / M.
  "Sita, born 1962, is my mother's sister" -> add, codes ["MZ"], birthday "1962".
  If a step on the way is named ("my brother Raj's son is Aarav"), put it in step_names: [{{"step": 0, "name": "Raj"}}] (0 = first step).
  Use add only for someone NEW. If the person named is already in the tree, or the words correct the tree, use change.
- change: correct the tree: link or unlink people who are already in it, delete a person, or change someone's details.
  Use it when the words fix something ("should be", "is actually", "is not", "wrong", "remove", "delete", "replace",
  "rename", "change", "died", "born in") or link two people who are both already there. One change per operation:
  action "link": person_name is the relation of other_name (relation "parent", "child" or "spouse").
    replace true when person_name takes the place of whoever holds that role now.
    "mom of Mohan should be Sita Devi" -> change, action link, person_name "Sita Devi", other_name "Mohan",
    relation "parent", replace true.  "Sita and Ram are married" -> change, link, "Sita", "Ram", "spouse", replace false.
  action "unlink": remove the link between person_name and other_name; relation says which link ("" = whatever links them).
    "delete Leela as second wife to Hari" -> change, action unlink, person_name "Leela", other_name "Hari", relation "spouse".
    "Ravi is not Mohan's son" -> change, unlink, person_name "Ravi", other_name "Mohan", relation "child".
  action "delete_person": remove person_name from the tree entirely (only when the words say to delete the person).
  action "update": set person_name's details: put only the details mentioned in changes, the rest ""
    (first_name, last_name, gender "Male"/"Female"/"Other", birthday and death_date as "1960", "1960-05" or "1960-05-12",
    deceased "yes"/"no"). "Hari Singh died in 1998" -> update, changes deceased "yes", death_date "1998".
  person_name / other_name may be "me" for the writer. For every other operation leave action, person_name, other_name,
  relation and all changes as "" and replace false; in a change, unused fields are "" too.
- confirm: the writer agrees to the change just proposed ("yes", "haan", "ठीक है", "ok add him").
- cancel: the writer declines ("no", "nahi", "rehne do").
- help: greetings, thanks, or anything that is not about the family tree.
One message can hold several operations ("my mom is Sita and my dad is Ram" -> two adds).

Keep names exactly as written (do not translate or romanize them). term = the kin word as the writer used it.
language = the language of the message: en, hi (Devanagari Hindi), hi-Latn (Hindi or Hinglish in Latin letters),
mr, bn, ta, te, gu, pa, or another BCP-47 code. If you truly cannot tell what is meant, return no operations
and put a short question in clarification, in the writer's language.

## Kinship words by code
{_glossary()}
"""

SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['language', 'operations', 'clarification'],
    'properties': {
        'language': {'type': 'string'},
        'clarification': {'type': ['string', 'null']},
        'operations': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['intent', 'anchor_name', 'codes', 'step_names', 'target_name', 'new_person', 'term',
                         'action', 'person_name', 'other_name', 'relation', 'replace', 'changes'],
            'properties': {
                'intent': {'type': 'string', 'enum': ['find', 'relate', 'add', 'change', 'confirm', 'cancel', 'help']},
                # change fields are plain strings ("" = not used): the API allows only 16 nullable fields
                'action': {'type': 'string', 'enum': ['', 'link', 'unlink', 'delete_person', 'update']},
                'person_name': {'type': 'string'},
                'other_name': {'type': 'string'},
                'relation': {'type': 'string', 'enum': ['', 'parent', 'child', 'spouse']},
                'replace': {'type': 'boolean'},
                'changes': {
                    'type': 'object', 'additionalProperties': False,
                    'required': ['first_name', 'last_name', 'gender', 'birthday', 'death_date', 'deceased'],
                    'properties': {'first_name': {'type': 'string'}, 'last_name': {'type': 'string'},
                                   'gender': {'type': 'string'}, 'birthday': {'type': 'string'},
                                   'death_date': {'type': 'string'},
                                   'deceased': {'type': 'string', 'enum': ['', 'yes', 'no']}}},
                'anchor_name': {'type': ['string', 'null']},
                'codes': {'type': 'array', 'items': {'type': 'string'}},
                'step_names': {'type': 'array', 'items': {
                    'type': 'object', 'additionalProperties': False, 'required': ['step', 'name'],
                    'properties': {'step': {'type': 'integer'}, 'name': {'type': 'string'}}}},
                'target_name': {'type': ['string', 'null']},
                'new_person': {
                    'type': 'object', 'additionalProperties': False,
                    'required': ['first_name', 'last_name', 'sex', 'birthday'],
                    'properties': {'first_name': {'type': ['string', 'null']}, 'last_name': {'type': ['string', 'null']},
                                   'sex': {'type': ['string', 'null']}, 'birthday': {'type': ['string', 'null']}}},
                'term': {'type': ['string', 'null']},
            }}},
    },
}


class AIParser:
    """Reads a message with the AI model from backend/.env (services/llm.py: any provider).
    Remembers failures for a while so requests stay fast, using the rule-based parser meanwhile."""

    def __init__(self):
        self._down_until = 0.0
        self.last_error: Optional[str] = None

    def available(self) -> bool:
        if os.environ.get('ASSISTANT_PARSER', 'auto') == 'rules':
            return False
        return time.time() >= self._down_until and llm.ready()

    def _fail(self, error, seconds=600):
        self.last_error = str(error)
        self._down_until = time.time() + seconds
        log.warning('AI model unavailable (%s), using rules: %s', llm.describe(), self.last_error)

    def complete(self, system: str, user: str, schema=None, effort='low') -> Optional[llm.Reply]:
        """The model's reply, or None when it can't be reached (the failure is remembered)."""
        if not self.available():
            return None
        try:
            return llm.complete(system, user, schema=schema, effort=effort)
        except llm.Unavailable as e:
            self._fail(e, e.retry_in)
            return None

    def parse(self, message: str, history: List[dict]) -> Optional[dict]:
        convo = ''.join(f"{'Writer' if h.get('role') == 'user' else 'App'}: {h.get('text', '')}\n"
                        for h in (history or [])[-6:])
        user = (f'Recent conversation:\n{convo}\n' if convo else '') + f'New message:\n{message}'
        reply = self.complete(SYSTEM_PROMPT, user, schema=SCHEMA, effort='low')
        if reply is None:
            return None
        if reply.refused:
            return {'language': detect_language(message), 'operations': [], 'parser': 'ai',
                    'clarification': None}
        try:
            data = json.loads(reply.text)
        except ValueError:
            log.warning('The AI model returned non-JSON: %r', reply.text[:200])
            return None
        return self._convert(data)

    @staticmethod
    def _convert(data: dict) -> dict:
        ops = []
        for o in data.get('operations') or []:
            codes = []
            for c in o.get('codes') or []:
                try:
                    parse_code(c)
                    codes.append(c)
                except ValueError:
                    log.info('Dropping bad kin code from the AI model: %r', c)
            np = o.get('new_person') or {}
            new_person = None
            if o.get('intent') == 'add':
                first = np.get('first_name') or (o.get('target_name') or '').split(' ')[0]
                new_person = {'firstName': first, 'lastName': np.get('last_name'),
                              'sex': kinship.sex_of(np.get('sex')) or (_sex_from_codes(codes) if codes else None),
                              'birthday': np.get('birthday')}
            hints = {int(s['step']): s['name'] for s in o.get('step_names') or [] if s.get('name')}
            target = o.get('target_name')
            if o.get('intent') == 'add' and not target and new_person:
                target = ' '.join(x for x in [new_person['firstName'], new_person['lastName']] if x)
            op = _op(o.get('intent'), anchor=o.get('anchor_name'), codes=codes, hints=hints,
                     target=target, new_person=new_person, term=o.get('term'))
            if o.get('intent') == 'change':
                ch = o.get('changes') or {}
                dead = {'yes': True, 'no': False}.get((ch.get('deceased') or '').lower())
                op['change'] = {
                    'action': o.get('action') or None, 'person': o.get('person_name') or None,
                    'other': o.get('other_name') or None,
                    'relation': o.get('relation') or None, 'replace': bool(o.get('replace')),
                    'fields': {k: v for k, v in {
                        'firstName': ch.get('first_name'), 'lastName': ch.get('last_name'),
                        'gender': ch.get('gender'), 'birthday': ch.get('birthday'),
                        'deathDate': ch.get('death_date'), 'deceased': dead}.items() if v not in (None, '')}}
            ops.append(op)
        return {'language': data.get('language') or 'en', 'operations': ops,
                'clarification': data.get('clarification'), 'parser': 'ai'}

    def translate(self, text: str, lang: str) -> str:
        """Replies for languages without templates."""
        try:
            reply = self.complete('Translate the family-tree app message into the requested language. Keep '
                                  'personal names unchanged. Reply with the translation only.',
                                  f'Language: {lang}\n\n{text}')
        except Exception as e:  # never fail a reply over translation
            log.info('Translation failed: %s', e)
            return text
        out = (reply.text or '').strip() if reply and not reply.refused else ''
        return out or text


ai = AIParser()


def parse(message: str, history: Optional[List[dict]] = None) -> dict:
    if ai.available():
        parsed = ai.parse(message, history or [])
        if parsed is not None:
            return parsed
    return parse_rules(message)


# ============================================================================
# Answering
# ============================================================================
_pending: Dict[str, dict] = {}
_pending_lock = threading.Lock()


class Assistant:
    def __init__(self, service):
        self.service = service
        from services.edit_planner import EditPlanner
        self.planner = EditPlanner(self, ai)

    def graph(self) -> KinGraph:
        """One shared, lazily filled graph until the next change (services/cache.py)."""
        return cache.get_or_build(('kingraph', self.service.database),
                                  lambda: KinGraph(self.service.driver, self.service.database))

    # ---- entry point ----------------------------------------------------------
    def handle(self, user_id: str, message: str, history: Optional[List[dict]] = None) -> dict:
        started = time.time()
        parsed = parse(message, history)
        lang = parsed.get('language') or 'en'
        tlang = lang if lang in kin_terms.REPLIES else 'en'
        me = self.service.find_person_claimed_by(user_id)
        g = self.graph()
        replies, results, pending, parts, changed = [], [], None, [], False

        if not parsed['operations']:
            replies.append(parsed.get('clarification') or kin_terms.reply(tlang, 'help'))
        # additions and corrections: the AI model plans them from the nearby tree, the code checks them
        edits = [op for op in parsed['operations'] if op['intent'] in ('add', 'change')]
        planned = False
        if edits and parsed.get('parser') == 'ai' and me:
            try:
                part = self.planner.plan(g, user_id, me, message, history, tlang)
                if part is not None:
                    parts.append(part)
                    planned = True
            except LookupError as e:
                replies.append(str(e))
                planned = True
        for op in parsed['operations']:
            intent = op['intent']
            if planned and intent in ('add', 'change'):
                continue
            try:
                if intent == 'confirm':
                    waiting = self.pending_for(user_id)
                    replies.append(self._confirm(user_id, g))
                    changed = changed or bool(waiting and 'created_results' in waiting)
                elif intent == 'cancel':
                    with _pending_lock:
                        had = _pending.pop(user_id, None)
                    replies.append(kin_terms.reply(tlang, 'cancelled' if had else 'nothing_pending'))
                elif intent == 'help':
                    replies.append(kin_terms.reply(tlang, 'help'))
                elif intent == 'find':
                    text, found = self._find(g, user_id, me, op, tlang)
                    replies.append(text)
                    results.extend(found)
                elif intent == 'relate':
                    text, found = self._relate(g, user_id, me, op, tlang)
                    replies.append(text)
                    results.extend(found)
                elif intent == 'add':
                    text, plan = self._plan_add(g, user_id, me, op, tlang, parts)
                    if plan:
                        parts.append(plan)
                    else:
                        replies.append(text)
                elif intent == 'change':
                    parts.append(self._plan_change(g, user_id, me, op, tlang))
                else:
                    replies.append(kin_terms.reply(tlang, 'help'))
            except LookupError as e:  # a reply already worded for the user
                replies.append(str(e))
        if parts:  # every addition and change in the message waits for one "yes"
            plan = self._bundle(user_id, tlang, parts)
            with _pending_lock:
                _pending[user_id] = plan
            replies.append(plan['summary'])
            pending = {'id': plan['id'], 'summary': plan['summary'], 'preview': plan.get('preview')}
        reply = '\n'.join(r for r in replies if r)
        if tlang != lang and lang != 'en':
            reply = ai.translate(reply, lang)
        return {'reply': reply, 'language': lang, 'results': results, 'pending': pending, 'changed': changed,
                'parser': parsed.get('parser'), 'ms': int((time.time() - started) * 1000),
                'operations': [{k: v for k, v in o.items() if k != 'hints'} for o in parsed['operations']]}

    # ---- helpers ---------------------------------------------------------------
    def _visible(self, g: KinGraph, pid: str, user_id: str) -> bool:
        p = g.person(pid)
        if not visibility.can_see(self.service, user_id, [pid]):
            return False  # another family's person
        return not p.get('isPrivate') or p.get('claimedBy') == user_id

    def _who(self, g: KinGraph, user_id: str, me: Optional[str], name: Optional[str], lang: str) -> str:
        """The person a name refers to, from the user's point of view. Raises LookupError with a reply."""
        if not name or name.strip().lower() in ('me', 'myself', 'i', 'मैं', 'मुझे', 'main', 'mujhe'):
            if not me:
                raise LookupError(kin_terms.reply(lang, 'no_profile'))
            return me
        if not me:
            raise LookupError(kin_terms.reply(lang, 'no_profile'))
        hits = [h for h in g.find_by_name(me, name) if self._visible(g, h['id'], user_id)]
        # someone with no family links (e.g. just unlinked) can't be reached through the family, but their
        # exact name still finds them; with an exact match in the family too, the user is asked which one
        seen = {h['id'] for h in hits}
        loose = [{'id': i, 'distance': 99, 'score': 1.0} for i in self._unlinked_named(g, name, user_id)
                 if i not in seen and self._visible(g, i, user_id)]
        if loose:
            hits = [h for h in hits if h['score'] >= 0.99] + loose
        if not hits:
            raise LookupError(kin_terms.reply(lang, 'unknown_person', name=name))
        top = [h for h in hits if h['score'] >= hits[0]['score'] - 0.01]
        if len(top) > 1:
            options = []
            for h in top[:5]:
                toks = g.relate(me, h['id'])
                term = kinship.name(toks, lang) if toks else 'not linked to you'
                options.append(f"{display_name(g.person(h['id']))} ({term})")
            raise LookupError(kin_terms.reply(lang, 'ambiguous_person', name=name, options='; '.join(options)))
        return top[0]['id']

    def _unlinked_named(self, g: KinGraph, name: str, user_id: str) -> List[str]:
        """People with this exact name (first, or first and last) and no family links at all."""
        start = name.strip().split(' ')[0].lower()[:3]
        if not start:
            return []
        with self.service.driver.session(database=self.service.database) as s:
            rows = s.run("""MATCH (p:Person) WHERE toLower(p.firstName) STARTS WITH $f
                              AND NOT (p)-[:PARENT_OF|SPOUSE_OF|PROPOSED_PARENT_OF]-(:Person)
                            RETURN p.id AS id""", f=start).data()
        return [r['id'] for r in rows if name_score(g.person(r['id']), name) >= 0.99]

    def _term(self, tokens: List[str], lang: str, word: Optional[str] = None) -> str:
        term = kinship.name(tokens, lang)
        if lang == 'en':
            detail = kinship.detail_en(tokens)
            if detail and detail != term:
                term = f'{term} ({detail})'
        return term

    def _anchor_label(self, g, anchor, me):
        return None if anchor == me else display_name(g.person(anchor))

    # ---- find -------------------------------------------------------------------
    def _find(self, g, user_id, me, op, lang):
        if not op['codes']:
            return kin_terms.reply(lang, 'help'), []
        anchor = self._who(g, user_id, me, op['anchor'], lang)
        found = [r for r in g.resolve_any(anchor, op['codes'], op['hints']) if self._visible(g, r['id'], user_id)]
        query_tokens = kinship.tokens_of(op['codes'][0])
        typed = (op.get('term') or '').strip()
        term = typed if typed and lang != 'en' else kinship.name(query_tokens, lang)
        owner = self._anchor_label(g, anchor, me)
        sex = kinship.code_sex(op['codes'][0])
        poss = kin_terms.possessive(lang, owner, sex)
        if not found:
            return kin_terms.reply(lang, 'none', poss=poss, term=term), []
        items, names = [], []
        for r in found:
            p = g.person(r['id'])
            real = kinship.name(r['tokens'], lang)
            detail = kinship.detail_en(r['tokens']) if lang == 'en' else None
            items.append({'id': r['id'], 'name': display_name(p), 'term': real, 'detail': detail,
                          'code': ''.join(r['tokens']), 'birthday': p.get('birthday') or None})
            extra = real if real != term else (detail or '')
            names.append(display_name(p) + (f' ({extra})' if extra else ''))
        if lang == 'en' and len(found) > 1:
            term = _plural_en(term)
        return kin_terms.reply(lang, 'find', poss=poss, term=term, names=', '.join(names)), items

    # ---- relate -------------------------------------------------------------------
    def _relate(self, g, user_id, me, op, lang):
        anchor = self._who(g, user_id, me, op['anchor'], lang)
        target = self._who(g, user_id, me, op['target'], lang)
        tp = g.person(target)
        owner = self._anchor_label(g, anchor, me)
        other = kin_terms.reply(lang, 'you') if owner is None else owner
        if target == anchor:
            return kin_terms.reply(lang, 'self', other=other), []
        tokens = g.relate(anchor, target)
        if tokens is None:
            return kin_terms.reply(lang, 'not_related', name=display_name(tp), other=other), []
        term = self._term(tokens, lang)
        poss = kin_terms.possessive(lang, owner, tp.get('sex'))
        item = {'id': target, 'name': display_name(tp), 'term': kinship.name(tokens, lang),
                'detail': kinship.detail_en(tokens) if lang == 'en' else None, 'code': ''.join(tokens),
                'birthday': tp.get('birthday') or None}
        return kin_terms.reply(lang, 'relate', name=display_name(tp), poss=poss, term=term), [item]

    # ---- add ------------------------------------------------------------------------
    def _plan_add(self, g, user_id, me, op, lang, earlier=()):
        """earlier: plans already made from this message, so "Vikram is my son and Sunita is his wife"
        can hang Sunita from Vikram before he exists. Such people go by 'o{index}:new' until "yes"."""
        np = op.get('new_person') or {}
        if not op['codes'] or not (np.get('firstName') or '').strip():
            return kin_terms.reply(lang, 'help'), None
        added = [(f'o{j}:new', p) for j, p in enumerate(earlier) if p.get('kind') == 'add']
        named = [ref for ref, p in added if op['anchor'] and name_score({'firstName': p['name'], 'lastName': ''},
                                                                       op['anchor']) >= 0.85]
        anchor = named[-1] if named else self._who(g, user_id, me, op['anchor'], lang)
        owner = dict(added)[anchor]['name'] if anchor in dict(added) else self._anchor_label(g, anchor, me)
        # links the earlier additions of this message would make, in message-wide names
        ren = lambda j, x: f'o{j}:{x}' if x == 'new' or x.startswith('tmp') else x
        said = [(k, ren(j, a), ren(j, b)) for j, p in enumerate(earlier) if p.get('kind') == 'add'
                for k, a, b in p['links']]
        sex_of = lambda pid: (dict(added)[pid]['sex'] if pid in dict(added) else None) if _is_new(pid) else g.sex(pid)

        def parents_of(pid):
            known = [] if _is_new(pid) else list(g.parents(pid))
            return known + [a for k, a, b in said if k == 'parent' and b == pid and a not in known]

        def spouses_of(pid):
            known = [] if _is_new(pid) else [x for x, st in g.spouses(pid).items() if st != 'previous']
            return known + [b if a == pid else a for k, a, b in said if k == 'spouse' and pid in (a, b)]
        if len(op['codes']) > 1:
            options = ' / '.join(self._term(kinship.tokens_of(c), lang) for c in op['codes'][:4])
            return kin_terms.reply(lang, 'ambiguous_step', options=options), None
        steps = parse_code(op['codes'][0])
        creates, links, notes = [], [], []
        cur, real = anchor, []

        def placeholder(sex):
            temp = f'tmp{len(creates)}'
            creates.append({'temp': temp, 'firstName': 'Unknown', 'lastName': '', 'gender': _gender(sex),
                            'placeholder': True})
            return temp

        # walk to the person the new relative hangs from
        for i, st in enumerate(steps[:-1]):
            hint = op['hints'].get(i)
            # someone added earlier in this message, by the same step from the same person
            just = [ref for ref, p in added if p['hang'] == cur and p['rel'] == st.rel and st.mod == p['mod']
                    and (not st.sex or p['sex'] in (None, st.sex))
                    and (not hint or name_score({'firstName': p['name'], 'lastName': ''}, hint) >= 0.8)]
            if just:
                cur = just[-1]
                real.append(st.code)
                continue
            if not _is_new(cur):
                cands = g.step_from(cur, st)
                if op['hints'].get(i):
                    cands = [c for c in cands if name_score(g.person(c[0]), op['hints'][i]) >= 0.8]
                if len(cands) == 1:
                    cur = cands[0][0]
                    real.append(cands[0][1])
                    continue
                if len(cands) > 1:
                    options = ', '.join(display_name(g.person(c[0])) for c in cands[:6])
                    return kin_terms.reply(lang, 'ambiguous_step', options=options), None
            role_tokens = real + [st.code]
            if st.rel == 'parent' and st.mod == '':
                temp = placeholder(st.sex)
                links.append(('parent', temp, cur))
                role = kinship.name(role_tokens, lang)
                notes.append(kin_terms.reply(lang, 'placeholder', poss=kin_terms.possessive(lang, owner, st.sex),
                                             role=role))
                cur = temp
                real.append(st.code)
                continue
            role = kinship.name(role_tokens, lang)
            raise LookupError(kin_terms.reply(lang, 'missing_step', poss=kin_terms.possessive(lang, owner, st.sex),
                                              role=role, role_en=kinship.name(role_tokens, 'en')))

        last = steps[-1]
        sex = np.get('sex') or last.sex
        full_name = ' '.join(x for x in [np.get('firstName'), np.get('lastName')] if x)
        term_tokens = real + [last.code]
        term = self._term(term_tokens, lang)
        poss = kin_terms.possessive(lang, owner, sex)
        new = {'temp': 'new', 'firstName': np['firstName'].strip(), 'lastName': (np.get('lastName') or '').strip(),
               'gender': _gender(sex), 'birthday': np.get('birthday') or ''}

        if not _is_new(cur):
            for pid, _ in g.step_from(cur, kinship.Step(last.rel, last.sex, '', last.mod if last.mod != 'h' else '')):
                if name_score(g.person(pid), full_name) >= 0.85:
                    return kin_terms.reply(lang, 'already', name=display_name(g.person(pid)), poss=poss,
                                           term=term), None

        if last.rel == 'parent' and last.mod == '':
            if not _is_new(cur):
                pars = [p for p in g.parents(cur)]
                same = [p for p in pars if sex and g.sex(p) == sex]
                if same or len(pars) >= 2:
                    existing = ', '.join(display_name(g.person(p)) for p in (same or pars))
                    return kin_terms.reply(lang, 'slot_taken', poss=poss, term=term, existing=existing), None
            links.append(('parent', 'new', cur))
        elif last.rel == 'parent':  # step-parent: spouse of the parent of the other sex
            want = 'M' if sex == 'F' else 'F' if sex == 'M' else None
            pars = [p for p in parents_of(cur) if not want or sex_of(p) == want]
            if len(pars) != 1:
                role = kinship.name(['M' if want == 'F' else 'F' if want == 'M' else 'P'], lang)
                raise LookupError(kin_terms.reply(lang, 'missing_step', poss=kin_terms.possessive(lang, owner, want),
                                                  role=role, role_en=kinship.name(['F' if want == 'M' else 'M'], 'en')))
            links.append(('spouse', pars[0], 'new'))
        elif last.rel == 'child':
            if last.mod == 's':
                sps = spouses_of(cur)
                if len(sps) != 1:
                    raise LookupError(kin_terms.reply(lang, 'missing_step', poss=kin_terms.possessive(lang, owner, None),
                                                      role=kinship.name(['E'], lang), role_en='spouse'))
                links.append(('parent', sps[0], 'new'))
            else:
                links.append(('parent', cur, 'new'))
                # a child of someone with one current spouse is the child of both
                sps = spouses_of(cur)
                if len(sps) == 1:
                    other = sps[0]
                    links.append(('parent', other, 'new'))
                    other_name = dict(added)[other]['name'] if other in dict(added) else display_name(g.person(other))
                    note = f"{other_name} will be the other parent."
                    notes.append(ai.translate(note, lang) if lang != 'en' else note)
        elif last.rel == 'spouse':
            links.append(('spouse', cur, 'new'))
        else:  # sibling: same parents
            if last.mod == 's':
                return kin_terms.reply(lang, 'help'), None
            pars = sorted(parents_of(cur), key=lambda p: sex_of(p) != 'M')
            if not pars:
                temp = placeholder(None)
                links.append(('parent', temp, cur))
                pars = [temp]
                notes.append(kin_terms.reply(lang, 'placeholder', poss=kin_terms.possessive(lang, owner, None),
                                             role=kinship.name(real + ['P'], lang)))
            if last.mod == 'h':
                pars = pars[:1]
            for p in pars:
                links.append(('parent', p, 'new'))

        creates.append(new)
        text = ' '.join([kin_terms.reply(lang, 'add_plan', name=full_name, poss=poss, term=term)] + notes)
        plan = {'kind': 'add', 'creates': creates, 'links': links, 'text': text,
                'done': kin_terms.reply(lang, 'added', name=full_name, poss=poss, term=term),
                'name': full_name, 'term': term, 'hang': cur, 'rel': last.rel, 'mod': last.mod, 'sex': sex}
        return text, plan

    def _confirm(self, user_id: str, g: KinGraph) -> str:
        with _pending_lock:
            plan = _pending.pop(user_id, None)
        if not plan or time.time() - plan['at'] > PLAN_TTL:
            return kin_terms.reply('en', 'nothing_pending') if not plan else kin_terms.reply(plan['lang'], 'nothing_pending')
        return self.execute(plan)

    def confirm(self, user_id: str, plan_id: Optional[str] = None) -> dict:
        with _pending_lock:
            plan = _pending.get(user_id)
            if plan and plan_id and plan['id'] != plan_id:
                plan = None
            if plan:
                _pending.pop(user_id, None)
        if not plan or time.time() - plan['at'] > PLAN_TTL:
            return {'reply': kin_terms.reply('en', 'nothing_pending'), 'results': [], 'pending': None}
        reply = self.execute(plan)
        return {'reply': reply, 'results': plan.get('created_results', []), 'pending': None,
                'changed': 'created_results' in plan,
                'language': plan['lang']}

    def cancel(self, user_id: str) -> dict:
        with _pending_lock:
            plan = _pending.pop(user_id, None)
        lang = plan['lang'] if plan else 'en'
        return {'reply': kin_terms.reply(lang, 'cancelled' if plan else 'nothing_pending'), 'results': [], 'pending': None}

    # ---- change: link, unlink, delete or edit people already in the tree ---------------
    _ROLE = {'parent': ('father', 'mother', 'parent'), 'child': ('son', 'daughter', 'child'),
             'spouse': ('husband', 'wife', 'spouse')}

    def _role(self, g, kind: str, pid: str) -> str:
        male, female, either = self._ROLE[kind]
        return {'M': male, 'F': female}.get(g.sex(pid), either)

    def _who_near(self, g, user_id, me, name, near, lang) -> str:
        """Like _who, but when several people share the name, take the one closest to `near`."""
        if not near or not name or name.strip().lower() in ('me', 'myself', 'i'):
            return self._who(g, user_id, me, name, lang)
        hits = [h for h in g.find_by_name(near, name) if self._visible(g, h['id'], user_id)]
        if not hits:
            return self._who(g, user_id, me, name, lang)
        top = [h for h in hits if h['score'] >= hits[0]['score'] - 0.01]
        nearest = min(h['distance'] for h in top)
        top = [h for h in top if h['distance'] == nearest]
        if len(top) > 1:
            options = '; '.join(display_name(g.person(h['id'])) for h in top[:5])
            raise LookupError(kin_terms.reply(lang, 'ambiguous_person', name=name, options=options))
        return top[0]['id']

    def _pair(self, g, user_id, me, a_name, b_name, lang):
        """Resolve two names that belong together, each helping to pick the other."""
        try:
            b = self._who(g, user_id, me, b_name, lang)
            return self._who_near(g, user_id, me, a_name, b, lang), b
        except LookupError:
            a = self._who(g, user_id, me, a_name, lang)
            return a, self._who_near(g, user_id, me, b_name, a, lang)

    def _links_between(self, a: str, b: str) -> List[dict]:
        with self.service.driver.session(database=self.service.database) as s:
            return s.run("""MATCH (x:Person {id: $a})-[r:PARENT_OF|SPOUSE_OF|PROPOSED_PARENT_OF]-(y:Person {id: $b})
                            RETURN r.id AS id, type(r) AS type, startNode(r) = x AS fromA""", a=a, b=b).data()

    def _parent_links(self, child: str) -> List[dict]:
        with self.service.driver.session(database=self.service.database) as s:
            return s.run("""MATCH (p:Person)-[r:PARENT_OF]->(:Person {id: $c})
                            RETURN p.id AS parent, r.id AS id, r.slot AS slot""", c=child).data()

    def _plan_change(self, g, user_id, me, op, lang) -> dict:
        """One correction, as steps for execute() and a line for the user to confirm. Raises LookupError."""
        ch = op.get('change') or {}
        action, rel = ch.get('action'), ch.get('relation')
        name = lambda pid: display_name(g.person(pid))
        steps, lines, done = [], [], []

        if action == 'link':
            if rel not in ('parent', 'child', 'spouse'):
                raise LookupError("Tell me how they are related: parent, child or spouse.")
            p, o = self._pair(g, user_id, me, ch.get('person'), ch.get('other'), lang)
            if p == o:
                raise LookupError('That is the same person twice.')
            if rel == 'spouse':
                if o in g.spouses(p):
                    raise LookupError(f"{name(p)} is already {name(o)}'s {self._role(g, 'spouse', p)}.")
                line = f"Make {name(p)} {name(o)}'s {self._role(g, 'spouse', p)}"
                if ch.get('replace'):
                    olds = [s for s, st in g.spouses(o).items() if st != 'previous']
                    for l in (l for s in olds for l in self._links_between(o, s) if l['type'] == 'SPOUSE_OF'):
                        steps.append(('unlink', l['id']))
                    if olds:
                        line += f", in place of {', '.join(name(s) for s in olds)}"
                steps.append(('spouse', p, o))
            else:
                parent, child = (p, o) if rel == 'parent' else (o, p)
                role = self._role(g, 'parent', parent)
                if parent in g.parents(child):
                    raise LookupError(f"{name(parent)} is already {name(child)}'s {role}.")
                current = self._parent_links(child)
                slot = None
                line = f"Make {name(parent)} {name(child)}'s {role}"
                if ch.get('replace') or len(current) >= 2:
                    # the parent of the same sex steps aside; otherwise the only one, if asked to replace
                    sex = g.sex(parent)
                    out = [c for c in current if sex and g.sex(c['parent']) == sex][:1]
                    if not out and len(current) == 1 and ch.get('replace'):
                        out = current
                    elif not out and len(current) >= 2:
                        raise LookupError(f"{name(child)} already has two parents "
                                          f"({', '.join(name(c['parent']) for c in current)}). "
                                          f"Who should {name(parent)} replace?")
                    for c in out:
                        steps.append(('unlink', c['id']))
                        slot = c['slot']
                    if out:
                        line += f", in place of {', '.join(name(c['parent']) for c in out)}"
                steps.append(('parent', parent, child, slot))
            lines.append(line)
            done.append(line.replace('Make ', 'Made ', 1))

        elif action == 'unlink':
            p, o = self._pair(g, user_id, me, ch.get('person'), ch.get('other'), lang)
            links = self._links_between(p, o)
            if rel == 'spouse':
                links = [l for l in links if l['type'] == 'SPOUSE_OF']
            elif rel == 'parent':
                links = [l for l in links if l['type'] != 'SPOUSE_OF' and l['fromA']]
            elif rel == 'child':
                links = [l for l in links if l['type'] != 'SPOUSE_OF' and not l['fromA']]
            if not links:
                what = f"{self._role(g, rel, p)} of {name(o)}" if rel in self._ROLE else f"linked to {name(o)}"
                raise LookupError(f"{name(p)} isn't recorded as {what}.")
            for l in links:
                kind = 'spouse' if l['type'] == 'SPOUSE_OF' else 'parent' if l['fromA'] else 'child'
                steps.append(('unlink', l['id']))
                lines.append(f"Remove {name(p)} as {name(o)}'s {self._role(g, kind, p)}")
                done.append(f"Removed {name(p)} as {name(o)}'s {self._role(g, kind, p)}")

        elif action == 'delete_person':
            pid = self._who(g, user_id, me, ch.get('person'), lang)
            if pid == me:
                raise LookupError("I can't delete your own profile from here.")
            why = self.service.deletion_blocker(pid, user_id)
            if why:
                raise LookupError(why)
            n = len(g.neighbors(pid))
            lines.append(f"Delete {name(pid)} from the tree" + (f", with their {n} family link{'s' if n != 1 else ''}"
                                                              if n else ''))
            done.append(f"Deleted {name(pid)}")
            steps.append(('delete', pid))

        elif action == 'update':
            pid = self._who(g, user_id, me, ch.get('person'), lang)
            fields = dict(ch.get('fields') or {})
            if 'gender' in fields:
                fields['gender'] = {'m': 'Male', 'f': 'Female', 'o': 'Other'}.get(str(fields['gender'])[:1].lower())
                if not fields['gender']:
                    fields.pop('gender')
            if not fields:
                raise LookupError(f"What should I change about {name(pid)}?")
            owner = g.person(pid).get('claimedBy')
            if owner and owner != user_id:
                raise LookupError(f"{name(pid)} looks after their own profile; only they can change it.")
            if not owner:
                from services.stewardship import Stewardship
                why = Stewardship(self.service).edit_blocker(pid, user_id, list(fields))
                if why:
                    raise LookupError(why)
            label = {'firstName': 'first name', 'lastName': 'surname', 'gender': 'gender', 'birthday': 'birthday',
                     'deathDate': 'date of death', 'deceased': 'deceased'}
            said = ', '.join(f"{label[k]} {'yes' if v is True else 'no' if v is False else v}" for k, v in fields.items())
            lines.append(f"Change {name(pid)}: {said}")
            done.append(f"Changed {name(pid)}: {said}")
            steps.append(('update', pid, fields))
        else:
            raise LookupError(kin_terms.reply('en', 'help'))

        if lang != 'en':
            lines = [ai.translate(t, lang) for t in lines]
            done = [ai.translate(t, lang) for t in done]
        return {'kind': 'change', 'steps': steps, 'lines': lines, 'done': done}

    def _bundle(self, user_id: str, lang: str, parts: List[dict]) -> dict:
        """All additions and changes of one message, as one plan that a single "yes" carries out."""
        steps, lines, done, adds = [], [], [], []
        for i, part in enumerate(parts):
            if part['kind'] == 'add':
                ren = lambda x, i=i: f'o{i}:{x}' if x == 'new' or x.startswith('tmp') else x
                for c in part['creates']:
                    steps.append(('create', ren(c['temp']), {k: v for k, v in c.items() if k != 'temp'}))
                for kind, a, b in part['links']:
                    steps.append(('parent', ren(a), ren(b), None) if kind == 'parent' else ('spouse', ren(a), ren(b)))
                adds.append({'temp': ren('new'), 'name': part['name'], 'term': part['term']})
                lines.append(part['text'] if len(parts) == 1 else part['text'].replace('?', '', 1))
                done.append(part['done'])
            else:
                steps += part['steps']
                lines += part['lines']
                done += part['done']
                adds += part.get('adds', [])
        # people the plan leaves with no links at all
        gone = [st[1] for st in steps if st[0] == 'unlink']
        deleted = {st[1] for st in steps if st[0] == 'delete'}
        alone = []
        if gone:
            with self.service.driver.session(database=self.service.database) as s:
                rows = s.run("""MATCH (p:Person)-[r:PARENT_OF|SPOUSE_OF|PROPOSED_PARENT_OF]-(:Person) WHERE r.id IN $gone
                                WITH DISTINCT p
                                OPTIONAL MATCH (p)-[k:PARENT_OF|SPOUSE_OF|PROPOSED_PARENT_OF]-(:Person)
                                WHERE NOT k.id IN $gone
                                WITH p, count(k) AS left WHERE left = 0 AND p.claimedBy IS NULL
                                RETURN p.id AS id, trim(p.firstName + ' ' + coalesce(p.lastName, '')) AS name""",
                             gone=gone).data()
            alone = [r for r in rows if r['id'] not in deleted and not any(
                st[0] in ('parent', 'spouse') and r['id'] in st[1:3] for st in steps)]
            if alone:
                note = (f"{', '.join(r['name'] for r in alone)} will then have no family links left. "
                        f"Say \"delete {alone[0]['name']}\" if they should go too.")
                lines.append(ai.translate(note, lang) if lang != 'en' else note)
        if len(parts) == 1 and parts[0]['kind'] == 'add':
            summary = lines[0]
        else:
            head, ask = 'I will:', 'Go ahead?'
            if lang != 'en':
                head, ask = ai.translate(head, lang), ai.translate(ask, lang)
            summary = '\n'.join([head] + [f'• {t}' for t in lines] + [ask])
        try:
            preview = self._preview(steps, user_id, {r['id'] for r in alone})
        except Exception:  # the picture is a help, never a reason to fail
            log.exception('assistant preview failed')
            preview = None
        return {'id': str(uuid.uuid4()), 'user': user_id, 'lang': lang, 'steps': steps, 'summary': summary,
                'done': done, 'adds': adds, 'at': time.time(), 'preview': preview}

    _LINKS = 'PARENT_OF|SPOUSE_OF|PROPOSED_PARENT_OF'

    def _preview(self, steps: list, user_id: str, alone: set) -> Optional[dict]:
        """A small picture of what a plan does: the people it touches and their links, each marked
        new (involves someone being added), corrected (between people already in the tree),
        removed, or kept (unchanged, for context)."""
        created = {st[1]: st[2] for st in steps if st[0] == 'create'}
        removed = [st[1] for st in steps if st[0] == 'unlink']
        deleted = {st[1] for st in steps if st[0] == 'delete'}
        updated = {st[1]: st[2] for st in steps if st[0] == 'update'}
        links = []
        for st in steps:
            if st[0] in ('parent', 'spouse'):
                a, b = st[1], st[2]
                links.append({'from': a, 'to': b, 'kind': st[0],
                              'status': 'new' if a in created or b in created else 'corrected'})
        if not links and not removed and not deleted:
            return None  # only details change: the sentence says it all
        with self.service.driver.session(database=self.service.database) as s:
            for r in s.run(f"""MATCH (a:Person)-[r:{self._LINKS}]->(b:Person) WHERE r.id IN $ids
                               RETURN a.id AS a, b.id AS b, type(r) AS t""", ids=removed):
                links.append({'from': r['a'], 'to': r['b'], 'status': 'removed',
                              'kind': 'spouse' if r['t'] == 'SPOUSE_OF' else 'parent'})
            for r in s.run(f"""MATCH (a:Person)-[r:{self._LINKS}]->(b:Person)
                               WHERE a.id IN $ids OR b.id IN $ids
                               RETURN a.id AS a, b.id AS b, type(r) AS t LIMIT 12""", ids=list(deleted)):
                links.append({'from': r['a'], 'to': r['b'], 'status': 'removed',
                              'kind': 'spouse' if r['t'] == 'SPOUSE_OF' else 'parent'})
            ids = {x for l in links for x in (l['from'], l['to'])} | deleted | set(updated)
            existing = [i for i in ids if i not in created]
            if len(ids) > 14:
                return None  # too much to draw; the list says it
            rows = s.run("""MATCH (p:Person) WHERE p.id IN $ids
                             RETURN p.id AS id, trim(p.firstName + ' ' + coalesce(p.lastName, '')) AS name,
                                    p.gender AS gender""", ids=existing).data()
            seen = {(l['from'], l['to'], l['kind']) for l in links}
            for r in s.run(f"""MATCH (a:Person)-[r:{self._LINKS}]->(b:Person)
                               WHERE a.id IN $ids AND b.id IN $ids AND NOT r.id IN $removed
                               RETURN a.id AS a, b.id AS b, type(r) AS t""", ids=existing, removed=removed):
                kind = 'spouse' if r['t'] == 'SPOUSE_OF' else 'parent'
                if (r['a'], r['b'], kind) not in seen and (r['b'], r['a'], kind) not in seen:
                    links.append({'from': r['a'], 'to': r['b'], 'kind': kind, 'status': 'kept'})
        me = self.service.find_person_claimed_by(user_id)
        people = []
        for r in rows:
            status = ('deleted' if r['id'] in deleted else 'alone' if r['id'] in alone
                      else 'changed' if r['id'] in updated else 'kept')
            people.append({'id': r['id'], 'name': r['name'], 'gender': r['gender'], 'status': status,
                           'you': bool(me) and r['id'] == me})
        for temp, c in created.items():
            people.append({'id': temp, 'name': ' '.join(x for x in (c.get('firstName'), c.get('lastName')) if x)
                           or 'Unknown', 'gender': c.get('gender'), 'status': 'new', 'you': False})
        return {'people': people, 'links': links}

    def execute(self, plan: dict) -> str:
        """Carry out a confirmed plan: everything in one transaction, or nothing."""
        svc, actor = self.service, plan['user']

        def work(tx):
            ids = {}
            real = lambda x: ids.get(x, x)
            for st in plan['steps']:
                kind = st[0]
                if kind == 'create':
                    c = st[2]
                    data = {k: v for k, v in c.items()
                            if k in ('firstName', 'lastName', 'gender', 'birthday', 'deathDate', 'deceased')}
                    if c.get('placeholder'):
                        data['misc'] = {'placeholder': True}
                    ids[st[1]] = svc._create_person_tx(tx, data, actor)
                elif kind == 'unlink':
                    svc._remove_link(tx, st[1], actor)
                elif kind == 'parent':
                    svc._add_parent(tx, real(st[2]), real(st[1]), slot=st[3], actor=actor)
                elif kind == 'spouse':
                    svc._add_spouse(tx, real(st[1]), real(st[2]), 'current', actor=actor)
                elif kind == 'delete':
                    tx.run("""MATCH (p:Person {id: $id}) OPTIONAL MATCH (x)-[:EDIT_OF|DISPUTE_OF]->(p)
                              DETACH DELETE x, p""", id=st[1]).consume()
            return ids

        try:
            with svc.driver.session(database=svc.database) as session:
                ids = session.execute_write(work)
            for st in plan['steps']:
                if st[0] == 'update':
                    svc.update_person(st[1], st[2], actor)
        except ValueError as e:
            return f'Nothing was changed: {e}'
        finally:
            cache.invalidate()  # "yes" arrives through the read-only ask route
        plan['created_results'] = [{'id': ids[a['temp']], 'name': a['name'], 'term': a['term']}
                                   for a in plan['adds'] if a['temp'] in ids]
        return '\n'.join(plan['done'])

    def pending_for(self, user_id: str) -> Optional[dict]:
        with _pending_lock:
            plan = _pending.get(user_id)
        return plan


def _is_new(pid: str) -> bool:
    """A person this plan would create: 'tmp…' inside one addition, 'o{i}:…' across a message."""
    return pid.startswith('tmp') or ':' in pid


def _gender(sex):
    return {'M': 'Male', 'F': 'Female'}.get(sex)


def _plural_en(term: str) -> str:
    head, sep, rest = term.partition(' (')
    irregular = {'child': 'children', 'grandchild': 'grandchildren', 'wife': 'wives'}
    for word, plural in irregular.items():
        if head.endswith(word):
            head = head[: -len(word)] + plural
            break
    else:
        if '-in-law' in head:
            head = head.replace('-in-law', 's-in-law', 1)
        elif not head.endswith('s'):
            head += 's'
    return head + (sep + rest if sep else '')


def status() -> dict:
    return {'parser': 'ai' if ai.available() else 'rules', 'provider': llm.provider(), 'model': llm.model(),
            'error': ai.last_error}
