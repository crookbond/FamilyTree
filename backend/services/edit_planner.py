"""
The AI model plans changes to the family tree; this code only checks them.

The writer's message goes to the AI model (services/llm.py: any provider) together with the part of the tree around them (people by
short ids p1, p2, ... and their parent and spouse links). The model answers with the exact change:
people to create, links to add or remove, people to delete, details to change, and one line per
change for the writer to confirm. The family reasoning ("their son", "his second wife", "my
father's brother") is the model's.

This module then checks every change against the real tree and the app's rules (who may edit
what, two parents at most, nobody their own ancestor) and turns it into the steps that
FamilyAssistant.execute() carries out after the writer says yes. Anything it can't accept comes
back as a LookupError worded for the writer, and nothing is planned.
"""
import json
import logging
import re
from typing import Dict, List, Optional, Tuple

from services.kinship import display_name, normalize_name

log = logging.getLogger(__name__)

CONTEXT_DEPTH = 4     # hops around the writer always shown
NAME_DEPTH = 10       # further people shown when the message names them
MAX_PEOPLE = 250

SYSTEM_PROMPT = """You keep a family tree up to date. The writer tells you about their family, in any language
or mix of languages; you turn what they say into exact changes to the tree.

You get the people near the writer, each with an id (p1, p2, ...), and the parent and spouse links
between them. Reply with the changes only:

- Use the listed ids for anyone already in the tree. Never create a second copy of a listed person.
  Pick between people of the same name by the relationships the writer describes; if it could
  still be more than one of them, ask which one.
- new_people: everyone the writer mentions who is not listed, each with a ref n1, n2, ...
  Fill only what the writer says; "" for the rest. Dates as YYYY-MM-DD, or YYYY for a year alone.
- add_links: kind "parent" means a is the parent of b; kind "spouse" means a and b are married.
  Refer to people by id or ref.
- A child of a couple is linked to both parents: "their son", "X and Y have a daughter", and also
  a child added to someone who has exactly one current spouse, unless the writer says otherwise.
- Someone described through relatives hangs from those relatives: a brother of p3 is a child of
  p3's parents. If a needed relative is not in the tree and not named, create them with first_name
  "Unknown" and nothing else, and link through them.
- remove_links: links that should go. "X's mother should be Y" removes X's link to the current
  mother and adds Y. "Delete Leela as Hari's second wife" removes that marriage only.
- delete_people: only when the writer asks for a person to be removed from the tree altogether.
- updates: details of listed people that the writer states (a name, gender, birthday, date of
  death, deceased yes/no); "" for every field they don't mention. Details of new people go in
  new_people instead.
- Change nothing the writer did not say. Questions in the message are answered elsewhere: ignore
  them. If there is nothing to change, return empty lists.
- If you can't tell who is meant or what should change, put one short question in ask, in the
  writer's language, and return no changes.
- lines: what you will do, for the writer to confirm, in the writer's language and from their point
  of view ("your son", "your wife's brother"; never the writer's own name). One line per person
  added, with all of that person's new links in it, and one line per other change, e.g. "Add Ishaan
  as your son, with Priya as his mother", "Add Meera as Arjun's wife", "Make Sita Devi
  Mohan's mother, in place of Leela", "Remove Leela as Hari's wife".
  done_lines: the same lines in the past tense."""

_TEXT = {'type': 'string'}
_GENDER = {'type': 'string', 'enum': ['', 'Male', 'Female', 'Other']}
_YESNO = {'type': 'string', 'enum': ['', 'yes', 'no']}
_DETAILS = {'first_name': _TEXT, 'last_name': _TEXT, 'gender': _GENDER, 'birthday': _TEXT,
            'death_date': _TEXT, 'deceased': _YESNO}


def _obj(props: dict) -> dict:
    return {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}


_LINK = _obj({'kind': {'type': 'string', 'enum': ['parent', 'spouse']}, 'a': _TEXT, 'b': _TEXT})
SCHEMA = _obj({
    'ask': _TEXT,
    'new_people': {'type': 'array', 'items': _obj({'ref': _TEXT, **_DETAILS})},
    'add_links': {'type': 'array', 'items': _LINK},
    'remove_links': {'type': 'array', 'items': _LINK},
    'delete_people': {'type': 'array', 'items': _TEXT},
    'updates': {'type': 'array', 'items': _obj({'person': _TEXT, **_DETAILS})},
    'lines': {'type': 'array', 'items': _TEXT},
    'done_lines': {'type': 'array', 'items': _TEXT},
})

_FIELD = {'first_name': 'firstName', 'last_name': 'lastName', 'gender': 'gender', 'birthday': 'birthday',
          'death_date': 'deathDate', 'deceased': 'deceased'}


def _fields(d: dict) -> dict:
    out = {}
    for k, key in _FIELD.items():
        v = (d.get(k) or '').strip()
        if not v:
            continue
        out[key] = (v == 'yes') if k == 'deceased' else v
    return out


class EditPlanner:
    def __init__(self, assistant, ai):
        self.a = assistant
        self.service = assistant.service
        self.ai = ai  # assistant.AIParser: the model from backend/.env, any provider

    # ---- what the model sees --------------------------------------------------------
    def context(self, g, me: str, message: str, user_id: str = '') -> Tuple[str, Dict[str, str]]:
        """The tree around the writer as text, and short id -> real id."""
        words = set(re.findall(r'\w+', message.lower()))
        seen, frontier, people = {me}, [me], [me]
        for depth in range(1, NAME_DEPTH + 1):
            g.load(frontier)
            nxt = []
            for x in frontier:
                for y, _ in g.neighbors(x):
                    if y not in seen:
                        seen.add(y)
                        nxt.append(y)
            for y in nxt:
                if depth <= CONTEXT_DEPTH or self._named(g.person(y), words, message):
                    people.append(y)
            frontier = nxt
            if not frontier or len(people) >= MAX_PEOPLE:
                break
        people = people[:MAX_PEOPLE]
        with self.service.driver.session(database=self.service.database) as s:
            # people this writer added who have no family links now, when the message names them
            loose = s.run("""MATCH (p:Person) WHERE p.createdBy = $u AND toLower(split(p.firstName, ' ')[0]) IN $w
                               AND NOT (p)-[:PARENT_OF|SPOUSE_OF|PROPOSED_PARENT_OF]-(:Person)
                             RETURN p.id AS id LIMIT 20""", u=user_id, w=sorted(words)).data()
            people += [r['id'] for r in loose if r['id'] not in people]
            extra = {r['id']: r for r in s.run(
                "MATCH (p:Person) WHERE p.id IN $ids RETURN p.id AS id, p.deathDate AS died, p.deceased AS dead",
                ids=people).data()}
        short = {pid: f'p{i + 1}' for i, pid in enumerate(people)}
        lines = []
        for pid in people:
            p = g.person(pid)
            bits = [display_name(p)]
            if p.get('gender'):
                bits.append(p['gender'].lower())
            if p.get('birthday'):
                bits.append(f"born {p['birthday']}")
            e = extra.get(pid) or {}
            if e.get('died'):
                bits.append(f"died {e['died']}")
            elif e.get('dead'):
                bits.append('deceased')
            lines.append(f"{short[pid]}: {', '.join(bits)}")
        links = []
        for pid in people:
            for c in sorted(g.children(pid)):
                if c in short:
                    links.append(f'{short[pid]} parent of {short[c]}')
            for sp, status in sorted(g.spouses(pid).items()):
                if sp in short and short[pid] < short[sp]:
                    links.append(f'{short[pid]} married to {short[sp]}' + (' (earlier marriage)' if status == 'previous' else ''))
        text = (f'The writer is {short[me]}.\n\nPeople:\n' + '\n'.join(lines)
                + '\n\nLinks:\n' + ('\n'.join(links) or '(none)'))
        return text, {v: k for k, v in short.items()}

    @staticmethod
    def _named(p: dict, words: set, message: str) -> bool:
        first = normalize_name(p.get('firstName'))
        return bool(first) and (first.split()[0] in words or first in message.lower())

    # ---- asking the model -------------------------------------------------------------
    def ask_model(self, context: str, message: str, history: List[dict]) -> Optional[dict]:
        convo = ''.join(f"{'Writer' if h.get('role') == 'user' else 'App'}: {h.get('text', '')}\n"
                        for h in (history or [])[-6:])
        user = (context + '\n\n' + (f'Recent conversation:\n{convo}\n' if convo else '')
                + f'Message from the writer:\n{message}')
        reply = self.ai.complete(SYSTEM_PROMPT, user, schema=SCHEMA, effort='medium')
        if reply is None or reply.refused:
            return None
        try:
            return json.loads(reply.text)
        except ValueError:
            log.warning('The AI edit plan was not JSON: %r', reply.text[:200])
            return None

    # ---- checking it -----------------------------------------------------------------
    def plan(self, g, user_id: str, me: str, message: str, history: List[dict], lang: str) -> Optional[dict]:
        """A plan part for FamilyAssistant._bundle, or None when the AI model can't be reached.
        Raises LookupError with a reply for the writer when the change can't be made."""
        context, real = self.context(g, me, message, user_id)
        data = self.ask_model(context, message, history)
        if data is None:
            return None
        if (data.get('ask') or '').strip() and not any(data.get(k) for k in
                                                         ('new_people', 'add_links', 'remove_links',
                                                          'delete_people', 'updates')):
            raise LookupError(data['ask'].strip())
        return self.check(g, user_id, me, data, real, lang)

    def check(self, g, user_id: str, me: str, data: dict, real: Dict[str, str], lang: str) -> dict:
        say = lambda t: self.ai.translate(t, lang) if lang != 'en' else t
        new = {}
        steps, adds = [], []
        for p in data.get('new_people') or []:
            ref = (p.get('ref') or '').strip()
            f = _fields(p)
            if not ref or not f.get('firstName'):
                continue
            temp = f'e:{ref}'
            new[ref] = temp
            steps.append(('create', temp, f))
            adds.append({'temp': temp, 'name': ' '.join(x for x in (f.get('firstName'), f.get('lastName')) if x),
                         'term': ''})

        def who(ref: str) -> str:
            ref = (ref or '').strip()
            if ref in real:
                return real[ref]
            if ref in new:
                return new[ref]
            raise LookupError(say("I couldn't work out who everyone in that is. Could you say it another way?"))

        name = lambda pid: next((a['name'] for a in adds if a['temp'] == pid), None) or display_name(g.person(pid))
        is_new = lambda pid: pid.startswith('e:')

        # links that go
        gone, freed_slots = [], {}
        for l in data.get('remove_links') or []:
            a, b = who(l.get('a')), who(l.get('b'))
            if is_new(a) or is_new(b):
                continue
            found = [x for x in self.a._links_between(a, b)
                     if (x['type'] == 'SPOUSE_OF') == (l.get('kind') == 'spouse')
                     and (l.get('kind') == 'spouse' or x['fromA'])]
            if not found:
                what = 'married to' if l.get('kind') == 'spouse' else 'a parent of'
                raise LookupError(say(f"{name(a)} isn't recorded as {what} {name(b)}, so there is nothing to remove."))
            for x in found:
                if x['id'] not in gone:
                    gone.append(x['id'])
                    steps.append(('unlink', x['id']))
                    if l.get('kind') == 'parent':
                        for pl in self.a._parent_links(b):
                            if pl['id'] == x['id']:
                                freed_slots.setdefault(b, []).append(pl['slot'])

        # links that come
        added_par: Dict[str, List[str]] = {}
        added_kids: Dict[str, List[str]] = {}
        removed_par = {(pl['parent'], c) for c in list(freed_slots) for pl in self.a._parent_links(c)
                       if pl['id'] in gone}
        for l in data.get('add_links') or []:
            a, b = who(l.get('a')), who(l.get('b'))
            if a == b:
                raise LookupError(say(f'{name(a)} cannot be linked to themselves.'))
            if l.get('kind') == 'spouse':
                if not is_new(a) and not is_new(b) and b in g.spouses(a):
                    continue
                steps.append(('spouse', a, b))
                continue
            if not is_new(b) and a in g.parents(b) and (a, b) not in removed_par:
                continue
            if a in added_par.get(b, []):
                continue
            if self._descends(g, a, b, added_kids):
                raise LookupError(say(f'{name(a)} cannot be a parent of {name(b)}: {name(b)} is already '
                                      f'one of their ancestors.'))
            added_par.setdefault(b, []).append(a)
            added_kids.setdefault(a, []).append(b)
            slots = freed_slots.get(b) or []
            steps.append(('parent', a, b, slots.pop(0) if slots else None))
        for child, pars in added_par.items():
            kept = [] if is_new(child) else [p for p in g.parents(child) if (p, child) not in removed_par]
            if len(kept) + len(pars) > 2:
                everyone = ', '.join(name(p) for p in kept + pars)
                raise LookupError(say(f'{name(child)} would have more than two parents ({everyone}). '
                                      f'Who should be replaced?'))

        # people who go
        for ref in data.get('delete_people') or []:
            pid = who(ref)
            if is_new(pid):
                continue
            if pid == me:
                raise LookupError(say("I can't delete your own profile from here."))
            why = self.service.deletion_blocker(pid, user_id)
            if why:
                raise LookupError(why)
            steps.append(('delete', pid))

        # details that change
        for u in data.get('updates') or []:
            pid = who(u.get('person'))
            f = _fields(u)
            if not f or is_new(pid):
                continue
            owner = g.person(pid).get('claimedBy')
            if owner and owner != user_id:
                raise LookupError(say(f'{name(pid)} looks after their own profile; only they can change it.'))
            if not owner:
                from services.stewardship import Stewardship
                why = Stewardship(self.service).edit_blocker(pid, user_id, list(f))
                if why:
                    raise LookupError(why)
            steps.append(('update', pid, f))

        # nobody new left floating
        linked = {x for st in steps if st[0] in ('parent', 'spouse') for x in st[1:3]}
        for a in adds:
            if a['temp'] not in linked:
                raise LookupError(say(f"How is {a['name']} related to you or someone in the tree?"))

        if not steps:
            raise LookupError(say('That is already how the tree has it, so there is nothing to change.'))
        lines = [t for t in (data.get('lines') or []) if t.strip()]
        done = [t for t in (data.get('done_lines') or []) if t.strip()] or lines
        order = {'create': 0, 'unlink': 1, 'parent': 2, 'spouse': 2, 'delete': 3, 'update': 4}
        steps.sort(key=lambda st: order[st[0]])
        return {'kind': 'change', 'steps': steps, 'lines': lines, 'done': done, 'adds': adds}

    @staticmethod
    def _descends(g, a: str, b: str, added_kids: Dict[str, List[str]]) -> bool:
        """Is a a descendant of b, counting links planned in this message?"""
        todo, seen = [b], set()
        while todo:
            x = todo.pop()
            if x == a:
                return True
            if x in seen:
                continue
            seen.add(x)
            todo += ([] if x.startswith('e:') else list(g.children(x))) + added_kids.get(x, [])
        return False
