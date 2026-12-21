import re
from neo4j import GraphDatabase
from config.config import Config
from typing import List, Optional, Dict
from models.person import Person
from models.relationship import Relationship
from models.user import User
from models.parent_claim import ParentClaim
from services.photos import Photos
import uuid
import json
from datetime import datetime

# Family links are Neo4j edges:
#   (parent:Person)-[:PARENT_OF {id, slot}]->(child:Person)   slot is 1 or 2
#   (a:Person)-[:SPOUSE_OF {id, status}]-(b:Person)           status 'current' or 'previous'
# Siblings, grandparents, uncles, cousins and step-relations are derived from these.
# The API still returns parent1/parent2/children/spouse on each person, built from the edges.

# ----------------------------------------------------------------------
# Link verification
#
# Each link stores facts; its verification is computed from them:
#   vouchedBy  user ids who say the link is true (whoever creates it vouches)
#   rejectedBy user ids on the link who said it is wrong
#   flaggedBy  other users who think it is wrong
#   citation   a source (document, record) supporting it
#   source     where it came from: app, gramps-import, legacy
#   history    JSON strings: {at, by, action, note}
#
# A link is satisfied at each end:
#   end has an account -> its owner vouched
#   end has no account -> a citation, or 2+ vouchers whose own profile is a
#                         descendant (or self) of the link's anchor
#                         (the parent, for PARENT_OF; either spouse, for SPOUSE_OF)
# verification: confirmed (both ends satisfied), pending (an account owner on the
# link has not vouched), unverified (otherwise).
# Disputed and competing links use other edge types so tree queries ignore them:
#   DISPUTED_PARENT_OF, DISPUTED_SPOUSE_OF, PROPOSED_PARENT_OF (another parent
#   proposed for a slot that is already filled).
# ----------------------------------------------------------------------
ACTIVE_TYPES = ('PARENT_OF', 'SPOUSE_OF')
DISPUTED_TYPE = {'PARENT_OF': 'DISPUTED_PARENT_OF', 'SPOUSE_OF': 'DISPUTED_SPOUSE_OF',
                 'PROPOSED_PARENT_OF': 'DISPUTED_PARENT_OF'}
ALL_LINK_TYPES = 'PARENT_OF|SPOUSE_OF|PROPOSED_PARENT_OF|DISPUTED_PARENT_OF|DISPUTED_SPOUSE_OF'
MAX_DEPTH = 12


def qualifying_vouchers(rel: str, anchors: List[str]) -> str:
    """Cypher: how many of rel's vouchers have a claimed profile that descends from an anchor."""
    cond = ' OR '.join(f'vp = {a} OR EXISTS {{ ({a})-[:PARENT_OF*1..{MAX_DEPTH}]->(vp) }}' for a in anchors)
    return (f"CASE WHEN size(coalesce({rel}.vouchedBy, [])) < 2 THEN 0 ELSE "
            f"size([u IN {rel}.vouchedBy WHERE EXISTS {{ MATCH (vp:Person {{claimedBy: u}}) WHERE {cond} }}]) END")


def link_fields(rel: str, anchors: List[str]) -> str:
    return (f"linkId: {rel}.id, vouchedBy: coalesce({rel}.vouchedBy, []), citation: {rel}.citation, "
            f"flagged: size(coalesce({rel}.flaggedBy, [])) > 0, qualifying: {qualifying_vouchers(rel, anchors)}")


def verification(owners: List[Optional[str]], vouched: List[str], citation: Optional[str], qualifying: int) -> str:
    satisfied = [(o in vouched) if o else (bool(citation) or qualifying >= 2) for o in owners]
    if all(satisfied):
        return 'confirmed'
    if any(o and o not in vouched for o in owners):
        return 'pending'
    return 'unverified'


# Pattern comprehensions that collect a person's links; append to a query that binds `p`.
PERSON_LINKS = f"""
    [(par:Person)-[r:PARENT_OF]->(p) | {{id: par.id, slot: r.slot, otherClaimedBy: par.claimedBy, {link_fields('r', ['par'])}}}] AS parents,
    [(p)-[r:PARENT_OF]->(c:Person) | {{id: c.id, slot: r.slot, otherClaimedBy: c.claimedBy, {link_fields('r', ['p'])}}}] AS children,
    [(p)-[s:SPOUSE_OF]-(sp:Person) | {{id: sp.id, status: s.status, otherClaimedBy: sp.claimedBy, {link_fields('s', ['p', 'sp'])}}}] AS spouses
"""

LINK_KEYS = ('parent1', 'parent2', 'children', 'spouse')

# Properties a client may set on a Person node directly.
# Optional free-text details; all may be left blank
DETAIL_PROPS = ('birthPlace', 'deathPlace', 'maidenName', 'nativeVillage', 'gotra', 'occupation')
DETAIL_MAX = 200
PERSON_PROPS = ('firstName', 'lastName', 'location', 'birthday', 'birthDate', 'deathDate',
                'gender', 'photoUrl', 'bio', 'claimedBy', 'isPrivate', 'misc', 'deceased') + DETAIL_PROPS
# Profile changes kept in each person's history (PersonEdit nodes) and that can be undone
HISTORY_FIELDS = tuple(k for k in PERSON_PROPS if k not in ('claimedBy', 'isPrivate', 'misc'))


def _contact(misc) -> tuple:
    """The phone and email recorded in a misc value (JSON text or dict)."""
    if isinstance(misc, str):
        try:
            misc = json.loads(misc or '{}')
        except ValueError:
            misc = {}
    misc = misc if isinstance(misc, dict) else {}
    return (str(misc.get('phone') or '').strip(), str(misc.get('email') or '').strip().lower())


def is_deceased(node) -> bool:
    """Marked deceased, or has a death date or place."""
    return bool(node.get('deceased') or node.get('deathDate') or node.get('deathPlace'))


def clean_details(props: dict) -> dict:
    """Trim the optional detail fields; refuse anything that isn't short text or a valid death date."""
    for k in DETAIL_PROPS:
        if k in props and props[k] is not None:
            if not isinstance(props[k], str):
                raise ValueError(f'{k} must be text')
            props[k] = props[k].strip()
            if len(props[k]) > DETAIL_MAX:
                raise ValueError(f'{k} must be at most {DETAIL_MAX} characters')
    d = props.get('deathDate')
    if d:
        if not isinstance(d, str) or not re.fullmatch(r'\d{4}(-\d{2}(-\d{2})?)?', d.strip()):
            raise ValueError('deathDate must look like YYYY, YYYY-MM or YYYY-MM-DD')
        props['deathDate'] = d.strip()
    if props.get('deceased') is not None and not isinstance(props['deceased'], bool):
        raise ValueError('deceased must be true or false')
    if props.get('deathDate') or props.get('deathPlace'):
        props['deceased'] = True  # a death date or place means they have passed away
    return props


def _now() -> str:
    return datetime.utcnow().isoformat()


def _event(actor: Optional[str], action: str, note: Optional[str] = None) -> str:
    return json.dumps({'at': _now(), 'by': actor, 'action': action, **({'note': note} if note else {})})


def new_link_props(actor: Optional[str], source: str = 'app', citation: Optional[str] = None,
                   extra: Optional[dict] = None) -> dict:
    props = {
        'id': str(uuid.uuid4()),
        'createdBy': actor,
        'createdAt': _now(),
        'source': source,
        'vouchedBy': [actor] if actor else [],
        'rejectedBy': [],
        'flaggedBy': [],
        'history': [_event(actor, 'created')],
    }
    if citation:
        props['citation'] = citation
    props.update(extra or {})
    return {k: v for k, v in props.items() if v is not None}


class Neo4jService:
    """Service for interacting with Neo4j database"""

    def __init__(self):
        self.driver = GraphDatabase.driver(
            Config.NEO4J_URI,
            auth=(Config.NEO4J_USER, Config.NEO4J_PASSWORD)
        )
        self.database = Config.NEO4J_DATABASE  # 'familytree' in prod, 'familytree-test' in test

    def close(self):
        """Close the database connection"""
        self.driver.close()

    # ------------------------------------------------------------------
    # Reading people
    # ------------------------------------------------------------------
    @staticmethod
    def _to_person(record) -> Person:
        node = record['p']
        misc_data = node.get('misc', '{}')
        if isinstance(misc_data, str):
            try:
                misc_data = json.loads(misc_data)
            except ValueError:
                misc_data = {}
        me = node.get('claimedBy')
        parents = {x['slot']: x['id'] for x in record['parents']}

        def link(kind, x, **extra):
            return {'id': x['linkId'], 'kind': kind, 'personId': x['id'],
                    'verification': verification([me, x['otherClaimedBy']], x['vouchedBy'],
                                                 x['citation'], x['qualifying']),
                    'vouches': len(x['vouchedBy']), 'cited': bool(x['citation']),
                    'flagged': x['flagged'], **extra}

        links = ([link('parent', x, slot=x['slot']) for x in record['parents']]
                 + [link('child', x, slot=x['slot']) for x in record['children']]
                 + [link('spouse', x, status=x['status'] or 'current') for x in record['spouses']])
        return Person(
            id=node['id'],
            first_name=node.get('firstName', ''),
            last_name=node.get('lastName', ''),
            location=node.get('location', ''),
            birthday=node.get('birthday', ''),
            parent_1=parents.get(1),
            parent_2=parents.get(2),
            spouse=[{'id': x['id'], 'status': x['status'] or 'current'} for x in record['spouses']],
            children=[x['id'] for x in record['children']],
            birth_date=node.get('birthDate'),
            death_date=node.get('deathDate'),
            deceased=is_deceased(node),
            birth_place=node.get('birthPlace'),
            death_place=node.get('deathPlace'),
            maiden_name=node.get('maidenName'),
            native_village=node.get('nativeVillage'),
            gotra=node.get('gotra'),
            occupation=node.get('occupation'),
            gender=node.get('gender'),
            photo_url=node.get('photoUrl') or node.get('aiPhotoUrl'),
            bio=node.get('bio'),
            claimed_by=me,
            is_private=node.get('isPrivate', False),
            misc=misc_data,
            links=links
        )

    def _query_persons(self, runner, match: str, **params) -> List[Person]:
        """`match` must bind `p`; `runner` is a session or transaction."""
        result = runner.run(f"{match} RETURN p, {PERSON_LINKS}", **params)
        return [self._to_person(r) for r in result]

    def _fetch_person(self, runner, person_id: str) -> Optional[Person]:
        found = self._query_persons(runner, "MATCH (p:Person {id: $id})", id=person_id)
        return found[0] if found else None

    # ------------------------------------------------------------------
    # Writing links (call inside a write transaction)
    # ------------------------------------------------------------------
    @staticmethod
    def _require_people(tx, *ids):
        found = tx.run("UNWIND $ids AS id MATCH (p:Person {id: id}) RETURN collect(p.id) AS ids",
                       ids=list(ids)).single()['ids']
        missing = [i for i in ids if i not in found]
        if missing:
            raise ValueError(f"Person not found: {', '.join(missing)}")

    def _check_parent_link(self, tx, parent_id: str, child_id: str):
        if parent_id == child_id:
            raise ValueError('A person cannot be their own parent')
        self._require_people(tx, parent_id, child_id)
        if tx.run("""MATCH (c:Person {id: $child}), (par:Person {id: $parent})
                     RETURN EXISTS { (c)-[:PARENT_OF*]->(par) } AS cycle""",
                  child=child_id, parent=parent_id).single()['cycle']:
            raise ValueError('That link would make someone their own ancestor')

    @staticmethod
    def _vouch(tx, link_id: str, actor: Optional[str], note: str = 'vouched'):
        if not actor:
            return
        tx.run(f"""MATCH (:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]-(:Person)
                   WITH DISTINCT r
                   SET r.vouchedBy = CASE WHEN $actor IN coalesce(r.vouchedBy, []) THEN r.vouchedBy
                                          ELSE coalesce(r.vouchedBy, []) + $actor END,
                       r.rejectedBy = [u IN coalesce(r.rejectedBy, []) WHERE u <> $actor],
                       r.history = coalesce(r.history, []) + $event""",
               id=link_id, actor=actor, event=_event(actor, note)).consume()

    @staticmethod
    def _create_link(tx, rel_type: str, from_id: str, to_id: str, props: dict) -> str:
        tx.run(f"""MATCH (a:Person {{id: $a}}), (b:Person {{id: $b}})
                   CREATE (a)-[r:{rel_type}]->(b) SET r = $props""",
               a=from_id, b=to_id, props=props).consume()
        return props['id']

    @staticmethod
    def _retype(tx, link_id: str, new_type: str, event: str, extra_set: str = '', **params) -> None:
        """Move a link to another edge type, keeping its properties (Cypher has no in-place retype)."""
        rec = tx.run(f"""MATCH (a:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]->(b:Person)
                         RETURN a.id AS a, b.id AS b, type(r) AS t, properties(r) AS props""",
                     id=link_id).single()
        if not rec:
            raise ValueError('Link not found')
        if rec['t'] == new_type:
            return
        tx.run(f"""MATCH (a:Person {{id: $a}})-[old:{rec['t']} {{id: $id}}]->(b:Person {{id: $b}})
                   CREATE (a)-[r:{new_type}]->(b)
                   SET r = $props, r.history = coalesce(r.history, []) + $event {extra_set}
                   DELETE old""",
               a=rec['a'], b=rec['b'], id=link_id, props=rec['props'], event=event, **params).consume()

    def _add_parent(self, tx, child_id: str, parent_id: str, slot: Optional[int] = None,
                    actor: Optional[str] = None, props: Optional[dict] = None,
                    allow_competing: bool = False) -> Dict:
        """
        Link parent -> child. Fathers prefer slot 1, mothers slot 2.
        If the slot is taken by someone else: with allow_competing, record a competing
        PROPOSED_PARENT_OF link for the family to resolve; otherwise raise.
        Returns {'id', 'state': 'linked' | 'existing' | 'competing'}.
        """
        self._check_parent_link(tx, parent_id, child_id)
        rec = tx.run("""MATCH (par:Person {id: $parent}), (c:Person {id: $child})
                        OPTIONAL MATCH (par)-[r:PARENT_OF]->(c)
                        OPTIONAL MATCH (par)-[q:PROPOSED_PARENT_OF]->(c)
                        RETURN r.id AS existing, q.id AS proposed, par.gender AS gender,
                               [(:Person)-[x:PARENT_OF]->(c) | x.slot] AS taken""",
                     parent=parent_id, child=child_id).single()
        if rec['existing']:
            self._vouch(tx, rec['existing'], actor)
            return {'id': rec['existing'], 'state': 'existing'}
        if rec['proposed']:
            self._vouch(tx, rec['proposed'], actor)
            return {'id': rec['proposed'], 'state': 'competing'}
        taken = set(rec['taken'])
        pref = [2, 1] if (rec['gender'] or '').lower() in ('female', 'f') else [1, 2]
        want = slot if slot in (1, 2) else None
        free = want if want and want not in taken else (
            next((s for s in pref if s not in taken), None) if not want else None)
        link_props = dict(props) if props else new_link_props(actor)
        if free:
            link_props['slot'] = free
            return {'id': self._create_link(tx, 'PARENT_OF', parent_id, child_id, link_props),
                    'state': 'linked'}
        if not allow_competing:
            raise ValueError('That person already has two parents')
        link_props['slot'] = want or pref[0]
        return {'id': self._create_link(tx, 'PROPOSED_PARENT_OF', parent_id, child_id, link_props),
                'state': 'competing'}

    def _set_parent(self, tx, child_id: str, parent_id: Optional[str], slot: int,
                    actor: Optional[str] = None) -> Optional[Dict]:
        """
        Put parent_id in the child's slot. An occupied slot is never overwritten: the new
        parent becomes a competing proposal. parent_id None removes the slot's link
        (see _remove_link for who may do that).
        """
        if slot not in (1, 2):
            raise ValueError('parent slot must be 1 or 2')
        current = tx.run("""MATCH (par:Person)-[r:PARENT_OF {slot: $slot}]->(:Person {id: $child})
                            RETURN par.id AS parent, r.id AS id""", slot=slot, child=child_id).single()
        if not parent_id:
            if current:
                self._remove_link(tx, current['id'], actor)
            return None
        if current and current['parent'] == parent_id:
            self._vouch(tx, current['id'], actor)
            return {'id': current['id'], 'state': 'existing'}
        # Same parent already in the other slot: leave it there.
        other = tx.run("""MATCH (:Person {id: $parent})-[r:PARENT_OF]->(:Person {id: $child})
                          RETURN r.id AS id""", parent=parent_id, child=child_id).single()
        if other:
            self._vouch(tx, other['id'], actor)
            return {'id': other['id'], 'state': 'existing'}
        return self._add_parent(tx, child_id, parent_id, slot, actor=actor, allow_competing=True)

    def _set_children(self, tx, parent_id: str, child_ids: List[str], actor: Optional[str] = None):
        child_ids = [c for c in dict.fromkeys(child_ids or []) if c]
        for rec in tx.run("""MATCH (:Person {id: $parent})-[r:PARENT_OF]->(c:Person)
                             WHERE NOT c.id IN $keep RETURN r.id AS id""",
                          parent=parent_id, keep=child_ids).data():
            self._remove_link(tx, rec['id'], actor)
        for c in child_ids:
            self._add_parent(tx, c, parent_id, actor=actor, allow_competing=True)

    @staticmethod
    def _normalize_spouse(entry):
        if isinstance(entry, dict):
            sid, status = entry.get('id'), entry.get('status')
        elif isinstance(entry, str) and entry.strip().startswith('{'):
            d = json.loads(entry)
            sid, status = d.get('id'), d.get('status')
        else:
            sid, status = entry, None
        status = status if status in ('current', 'previous') else 'current'
        return sid, status

    def _add_spouse(self, tx, a: str, b: str, status: str = 'current', actor: Optional[str] = None,
                    props: Optional[dict] = None) -> Dict:
        if a == b:
            raise ValueError('A person cannot be their own spouse')
        self._require_people(tx, a, b)
        existing = tx.run("""MATCH (:Person {id: $a})-[r:SPOUSE_OF]-(:Person {id: $b})
                             RETURN r.id AS id, r.status AS status""", a=a, b=b).single()
        if existing:
            if existing['status'] != status:
                tx.run("""MATCH (:Person {id: $a})-[r:SPOUSE_OF]-(:Person {id: $b})
                          SET r.status = $status, r.history = coalesce(r.history, []) + $event""",
                       a=a, b=b, status=status, event=_event(actor, f'marriage status set to {status}')).consume()
            self._vouch(tx, existing['id'], actor)
            return {'id': existing['id'], 'state': 'existing'}
        link_props = dict(props) if props else new_link_props(actor)
        link_props['status'] = status
        return {'id': self._create_link(tx, 'SPOUSE_OF', a, b, link_props), 'state': 'linked'}

    def _set_spouses(self, tx, person_id: str, spouses: list, actor: Optional[str] = None):
        wanted = dict(self._normalize_spouse(s) for s in (spouses or []))
        wanted.pop(None, None)
        for rec in tx.run("""MATCH (:Person {id: $id})-[r:SPOUSE_OF]-(sp:Person)
                             WHERE NOT sp.id IN $keep RETURN r.id AS id""",
                          id=person_id, keep=list(wanted)).data():
            self._remove_link(tx, rec['id'], actor)
        for sid, status in wanted.items():
            self._add_spouse(tx, person_id, sid, status, actor=actor)

    def _remove_link(self, tx, link_id: str, actor: Optional[str]):
        """
        Remove a link from the tree.
          no actor (scripts/tests) or the creator of a link nobody else vouched for: delete it
          a person on the link: mark it disputed (kept, out of the tree, reversible)
          anyone else: not allowed; they can flag it instead
        """
        rec = tx.run(f"""MATCH (a:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]->(b:Person)
                         RETURN r.createdBy AS createdBy, coalesce(r.vouchedBy, []) AS vouched,
                                [a.claimedBy, b.claimedBy] AS owners""", id=link_id).single()
        if not rec:
            raise ValueError('Link not found')
        others = [v for v in rec['vouched'] if v != actor]
        if not actor or (rec['createdBy'] == actor and not others):
            tx.run(f"MATCH (:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]->(:Person) DELETE r", id=link_id).consume()
        elif actor in rec['owners']:
            self.reject_link_tx(tx, link_id, actor, 'removed from profile')
        else:
            raise ValueError('Only the people on this link can remove it. You can flag it instead.')

    def _apply_links(self, tx, person_id: str, data: dict, actor: Optional[str] = None):
        """Turn parent1/parent2/children/spouse fields of an API payload into links."""
        if 'parent1' in data:
            self._set_parent(tx, person_id, data['parent1'] or None, 1, actor)
        if 'parent2' in data:
            self._set_parent(tx, person_id, data['parent2'] or None, 2, actor)
        if 'children' in data:
            self._set_children(tx, person_id, data['children'], actor)
        if 'spouse' in data:
            self._set_spouses(tx, person_id, data['spouse'], actor)

    # Person operations
    @staticmethod
    def _clean_first_name(value) -> str:
        name = value.strip() if isinstance(value, str) else ''
        if not name:
            raise ValueError('First name is required')
        return name

    def find_person_claimed_by(self, user_id: str) -> Optional[str]:
        with self.driver.session(database=self.database) as session:
            rec = session.run("MATCH (p:Person {claimedBy: $u}) RETURN p.id AS id LIMIT 1", u=user_id).single()
            return rec['id'] if rec else None

    def create_person(self, person_data: dict, actor: Optional[str] = None) -> Person:
        """Create a new person node, plus any parent1/parent2/children/spouse links given"""
        person_data = dict(person_data or {})
        person_data['firstName'] = self._clean_first_name(person_data.get('firstName'))
        person_id = str(uuid.uuid4())
        props = clean_details({k: person_data.get(k) for k in PERSON_PROPS})
        props['location'] = props['location'] or ''
        props['birthday'] = props['birthday'] or ''
        props['isPrivate'] = bool(props['isPrivate'])
        props['misc'] = json.dumps(person_data.get('misc') or {}) \
            if not isinstance(person_data.get('misc'), str) else person_data['misc']
        props = {k: v for k, v in props.items() if v is not None}
        props['id'] = person_id
        if actor:
            props['createdBy'] = actor  # who added this person (decides who may delete them)
        props['createdAt'] = _now()

        def tx(t):
            t.run("CREATE (p:Person) SET p = $props", props=props).consume()
            self._apply_links(t, person_id, person_data, actor)
            return self._fetch_person(t, person_id)

        with self.driver.session(database=self.database) as session:
            return session.execute_write(tx)

    def _create_person_tx(self, tx, person_data: dict, actor: Optional[str] = None) -> str:
        """Create a person inside an open transaction (no links); returns the new id."""
        props = clean_details({k: person_data.get(k) for k in PERSON_PROPS})
        props['firstName'] = self._clean_first_name(props.get('firstName'))
        props['lastName'] = props.get('lastName') or ''
        props['location'] = props.get('location') or ''
        props['birthday'] = props.get('birthday') or ''
        props['isPrivate'] = bool(props.get('isPrivate'))
        props['misc'] = json.dumps(person_data.get('misc') or {})
        props = {k: v for k, v in props.items() if v is not None}
        props['id'] = str(uuid.uuid4())
        if actor:
            props['createdBy'] = actor
        props['createdAt'] = _now()
        tx.run("CREATE (p:Person) SET p = $props", props=props).consume()
        return props['id']

    def get_person(self, person_id: str, requesting_user_id: Optional[str] = None) -> Optional[Person]:
        """
        Get a person by ID with privacy filtering

        Args:
            person_id: Person ID to retrieve
            requesting_user_id: User requesting the data (for privacy filtering)

        Returns:
            Person object if found and accessible, None if not found or private
        """
        with self.driver.session(database=self.database) as session:
            person = self._fetch_person(session, person_id)
        if person and person.is_private:
            if not requesting_user_id or person.claimed_by != requesting_user_id:
                return None  # Hide from everyone else
        return person

    def get_tree(self, root_id: str, up: int, down: int, requesting_user_id: Optional[str] = None,
                 limit: int = 1500, wide: bool = False) -> Optional[dict]:
        """
        A whole family tree around one person, in one round trip to the database:
        `up` generations of ancestors, `down` generations of descendants, plus everyone's
        spouses and the other parent of each descendant. With `wide`, the descendants of every
        ancestor too (uncles, aunts, cousins and their families), down to the same depth.
        Generations: ancestors negative, root 0, descendants positive. If it would exceed
        `limit` people, the deepest generations are left out (truncatedBelow says from where).
        """
        up, down = max(0, min(int(up), 12)), max(0, min(int(down), 15))
        limit = max(50, min(int(limit), 6000))

        def work(tx):
            if not tx.run("MATCH (r:Person {id: $id}) RETURN r.id", id=root_id).single():
                return None
            gen = {root_id: 0}
            if up:
                for rec in tx.run(f"""MATCH p = (a:Person)-[:PARENT_OF*1..{up}]->(:Person {{id: $id}})
                                      RETURN a.id AS id, min(length(p)) AS d""", id=root_id):
                    gen.setdefault(rec['id'], -rec['d'])
            truncated = None
            if down or (wide and up):
                below = {}
                starts = list(gen) if wide else [root_id]
                reach = min(max(-g for g in gen.values()) + down, 27)
                if reach:
                    # each descendant's generation comes from the nearest start (ancestor or root)
                    for rec in tx.run(f"""UNWIND $starts AS sid
                                          MATCH p = (:Person {{id: sid}})-[:PARENT_OF*1..{reach}]->(d:Person)
                                          RETURN d.id AS id, sid, min(length(p)) AS d""", starts=starts):
                        if rec['id'] in gen and gen[rec['id']] <= 0:
                            continue  # an ancestor (or the root) reached again
                        g = gen[rec['sid']] + rec['d']
                        if g > down:
                            continue
                        best = below.get(rec['id'])
                        if best is None or rec['d'] < best[1]:
                            below[rec['id']] = (g, rec['d'])
                below = {k: g for k, (g, _) in below.items()}
                lowest = min(below.values(), default=1)
                room, keep_to = limit - len(gen), lowest - 1
                for depth in range(lowest, down + 1):
                    n = sum(1 for d in below.values() if d == depth)
                    if n * 2 > room:  # leave room for their spouses
                        truncated = depth
                        break
                    room -= n * 2
                    keep_to = depth
                for pid, d in below.items():
                    if d <= keep_to:
                        gen.setdefault(pid, d)
            core = list(gen)
            ancestors = {pid for pid, g in gen.items() if g < 0} | {root_id}
            # spouses of everyone, and the other parent of each descendant, at their partner's generation
            for rec in tx.run("""UNWIND $ids AS id MATCH (c:Person {id: id})-[:SPOUSE_OF]-(s:Person)
                                 RETURN c.id AS c, s.id AS s""", ids=core):
                gen.setdefault(rec['s'], gen[rec['c']])
            kids = [pid for pid in core if pid not in ancestors]
            for rec in tx.run("""UNWIND $ids AS id MATCH (o:Person)-[:PARENT_OF]->(d:Person {id: id})
                                 RETURN d.id AS d, o.id AS o""", ids=kids):
                gen.setdefault(rec['o'], gen[rec['d']] - 1)
            ids = list(gen)
            people = [dict(r['p']) for r in tx.run("UNWIND $ids AS id MATCH (p:Person {id: id}) RETURN p", ids=ids)]
            parent_links = [r.data() for r in tx.run(f"""
                UNWIND $ids AS id MATCH (a:Person)-[e:PARENT_OF]->(b:Person {{id: id}}) WHERE a.id IN $ids
                RETURN a.id AS parent, b.id AS child, a.claimedBy AS aOwner, b.claimedBy AS bOwner,
                       {{{link_fields('e', ['a'])}}} AS link""", ids=ids)]
            spouse_links = [r.data() for r in tx.run(f"""
                UNWIND $ids AS id MATCH (a:Person {{id: id}})-[e:SPOUSE_OF]->(b:Person) WHERE b.id IN $ids
                RETURN a.id AS a, b.id AS b, e.status AS status, a.claimedBy AS aOwner, b.claimedBy AS bOwner,
                       {{{link_fields('e', ['a', 'b'])}}} AS link""", ids=ids)]
            top = [pid for pid, g in gen.items() if g == -up] if up else [root_id]
            more_above = tx.run("""UNWIND $ids AS id MATCH (:Person)-[:PARENT_OF]->(:Person {id: id})
                                   RETURN count(*) > 0 AS more""", ids=top).single()['more']
            return gen, people, parent_links, spouse_links, truncated, more_above

        with self.driver.session(database=self.database) as session:
            found = session.execute_read(work)
        if found is None:
            return None
        gen, people, parent_links, spouse_links, truncated, more_above = found

        def ver(row):
            l = row['link']
            return verification([row['aOwner'], row['bOwner']], l['vouchedBy'], l['citation'], l['qualifying'])

        out_people = []
        for p in people:
            hidden = p.get('isPrivate') and p.get('claimedBy') != requesting_user_id
            out_people.append({
                'id': p['id'], 'generation': gen[p['id']],
                'firstName': 'Private' if hidden else p.get('firstName') or '',
                'lastName': '' if hidden else p.get('lastName') or '',
                'gender': None if hidden else p.get('gender'),
                'birthday': None if hidden else (p.get('birthday') or None),
                'deathDate': None if hidden else (p.get('deathDate') or None),
                'deceased': False if hidden else is_deceased(p),
                **Photos.shown(p, None, bool(hidden)),
                'isMe': bool(requesting_user_id) and p.get('claimedBy') == requesting_user_id,
                'claimed': bool(p.get('claimedBy')),
                'private': bool(hidden),
            })
        return {
            'rootId': root_id, 'up': up, 'down': down, 'wide': wide, 'limit': limit, 'truncatedBelow': truncated,
            'moreAbove': more_above,
            'people': out_people,
            'parentLinks': [{'parent': r['parent'], 'child': r['child'], 'verification': ver(r)} for r in parent_links],
            'spouseLinks': [{'a': r['a'], 'b': r['b'], 'status': r['status'] or 'current', 'verification': ver(r)}
                            for r in spouse_links],
        }

    def get_all_persons(self) -> List[Person]:
        """Get all persons (including private ones - for admin/internal use)"""
        with self.driver.session(database=self.database) as session:
            return self._query_persons(session, "MATCH (p:Person)")

    def search_persons(self, requesting_user_id: Optional[str] = None, include_private: bool = False) -> List[Person]:
        """
        Search persons with privacy filtering

        Args:
            requesting_user_id: User requesting the search (for privacy filtering)
            include_private: Deprecated - privacy now based on ownership

        Returns:
            List of Person objects (excludes private nodes unless owned by user)
        """
        with self.driver.session(database=self.database) as session:
            if requesting_user_id:
                return self._query_persons(
                    session,
                    "MATCH (p:Person) WHERE coalesce(p.isPrivate, false) = false OR p.claimedBy = $userId",
                    userId=requesting_user_id)
            return self._query_persons(session, "MATCH (p:Person) WHERE coalesce(p.isPrivate, false) <> true")

    def find_person_by_phone(self, phone: str) -> Optional[Person]:
        """
        Find an unclaimed person by phone number in misc field

        Args:
            phone: Phone number to search for

        Returns:
            Person object if found and unclaimed, None otherwise
        """
        with self.driver.session(database=self.database) as session:
            candidates = self._query_persons(
                session,
                "MATCH (p:Person) WHERE p.misc CONTAINS $phone AND p.claimedBy IS NULL",
                phone=phone)
        # Verify phone is actually in misc (not just substring match)
        for person in candidates:
            if person.misc.get('phone') == phone:
                return person
        return None

    def toggle_privacy(self, person_id: str, user_id: str) -> Optional[Person]:
        """
        Toggle privacy setting for a person
        Only the user who claimed the node can toggle privacy

        Args:
            person_id: ID of the person to toggle privacy
            user_id: ID of the user requesting the change

        Returns:
            Updated Person object or None if not authorized
        """
        with self.driver.session(database=self.database) as session:
            updated = session.run("""
                MATCH (p:Person {id: $personId}) WHERE p.claimedBy = $userId
                SET p.isPrivate = NOT coalesce(p.isPrivate, false)
                RETURN p.id AS id""", personId=person_id, userId=user_id).single()
            if not updated:
                return None  # User doesn't own this node
            return self._fetch_person(session, person_id)

    def clean_value(self, field: str, value):
        """One profile value as update_person would store it (ValueError if it isn't allowed)."""
        if value is None or (isinstance(value, str) and not value.strip()):
            if field == 'firstName':
                raise ValueError('First name is required')
            return None
        if field == 'deceased':
            return clean_details({'deceased': value})['deceased']
        if not isinstance(value, str):
            raise ValueError(f'{field} must be text')
        v = clean_details({field: value.strip()})[field]
        limit = 2000 if field == 'bio' else DETAIL_MAX
        if len(v) > limit:
            raise ValueError(f'{field} must be at most {limit} characters')
        return self._clean_first_name(v) if field == 'firstName' else v

    def update_person(self, person_id: str, person_data: dict, actor: Optional[str] = None,
                      undoes: Optional[str] = None) -> Optional[Person]:
        """Update a person's properties; parent1/parent2/children/spouse fields update the edges.
        Changes to HISTORY_FIELDS made by a user (actor) are kept as a PersonEdit."""
        props = clean_details({k: v for k, v in person_data.items() if k in PERSON_PROPS})
        if 'firstName' in props:
            props['firstName'] = self._clean_first_name(props['firstName'])
        if isinstance(props.get('misc'), dict):
            props['misc'] = json.dumps(props['misc'])

        def tx(t):
            rec = t.run("MATCH (p:Person {id: $id}) RETURN properties(p) AS old", id=person_id).single()
            if not rec:
                return None
            old = dict(rec['old'])
            t.run("MATCH (p:Person {id: $id}) SET p += $props", id=person_id, props=props)
            if actor and 'misc' in props and _contact(old.get('misc')) != _contact(props['misc']):
                # who recorded a phone or email, for services/contact_match.py's question
                t.run("MATCH (p:Person {id: $id}) SET p.contactAddedBy = $by", id=person_id, by=actor)
            blank = lambda v: None if v == '' else v
            changes = [{'field': k, 'from': old.get(k), 'to': props[k]} for k in HISTORY_FIELDS
                       if k in props and blank(old.get(k)) != blank(props[k])]
            if actor and changes:
                t.run("""MATCH (p:Person {id: $id})
                         CREATE (e:PersonEdit {id: $eid, at: $at, by: $by, changes: $changes,
                                               fields: $fields, undoes: $undoes})-[:EDIT_OF]->(p)""",
                      id=person_id, eid=str(uuid.uuid4()), at=_now(), by=actor,
                      changes=json.dumps(changes), fields=[c['field'] for c in changes], undoes=undoes)
            self._apply_links(t, person_id, person_data, actor)
            return self._fetch_person(t, person_id)

        with self.driver.session(database=self.database) as session:
            return session.execute_write(tx)

    def deletion_blocker(self, person_id: str, user_id: str) -> Optional[str]:
        """
        Why user_id may not delete this person, or None if they may.
          - a profile with an account: only its owner
          - anyone else: only whoever added them, and only while no other account has
            vouched for any of their links (then the family relies on them)
        """
        with self.driver.session(database=self.database) as session:
            rec = session.run(f"""
                MATCH (p:Person {{id: $id}})
                OPTIONAL MATCH (p)-[r:{ALL_LINK_TYPES}]-(:Person)
                WITH p, collect(coalesce(r.vouchedBy, [])) AS lists
                RETURN p.claimedBy AS owner, p.createdBy AS createdBy, p.firstName AS name,
                       reduce(acc = [], l IN lists | acc + [u IN l WHERE NOT u IN acc]) AS vouchers
                """, id=person_id).single()
        if not rec:
            return None
        if rec['owner']:
            return None if rec['owner'] == user_id else \
                'This profile belongs to someone else; only they can delete it'
        if rec['createdBy'] and rec['createdBy'] != user_id:
            return f"Only the person who added {rec['name']} can delete them"
        others = [u for u in rec['vouchers'] if u and u != user_id]
        if others:
            return (f"Other relatives have confirmed links to {rec['name']}, so they can't be deleted. "
                    "Reject the links you think are wrong instead.")
        return None

    def delete_person(self, person_id: str) -> bool:
        """Delete a person and all their relationships"""
        with self.driver.session(database=self.database) as session:
            query = """
            MATCH (p:Person {id: $id})
            OPTIONAL MATCH (x)-[:EDIT_OF|DISPUTE_OF]->(p)
            DETACH DELETE x, p
            """
            result = session.run(query, id=person_id)
            return result.consume().counters.nodes_deleted > 0

    # Relationship operations
    def create_relationship(self, rel_data: dict, actor: Optional[str] = None) -> Relationship:
        """
        Create a family link. Types (fromPersonId -> toPersonId):
          parent:  from is a parent of to
          child:   from is a child of to
          spouse:  from and to are married (optional status: current/previous)
          sibling: to gets the same parents as from (siblings are derived, not stored)
        """
        rel_type = (rel_data.get('type') or '').lower()
        a, b = rel_data.get('fromPersonId'), rel_data.get('toPersonId')
        citation = (rel_data.get('citation') or '').strip() or None
        if not a or not b:
            raise ValueError('fromPersonId and toPersonId are required')

        def tx(t):
            props = new_link_props(actor, citation=citation)
            if rel_type == 'parent':
                res = self._add_parent(t, b, a, rel_data.get('parentSlot'), actor, props, allow_competing=True)
            elif rel_type == 'child':
                res = self._add_parent(t, a, b, rel_data.get('parentSlot'), actor, props, allow_competing=True)
            elif rel_type == 'spouse':
                res = self._add_spouse(t, a, b, rel_data.get('status') or 'current', actor, props)
            elif rel_type == 'sibling':
                parents = t.run("""MATCH (par:Person)-[r:PARENT_OF]->(:Person {id: $a})
                                   RETURN par.id AS id, r.slot AS slot""", a=a).data()
                if not parents:
                    raise ValueError('Add a parent for this person before adding a sibling')
                for par in parents:
                    self._add_parent(t, b, par['id'], par['slot'], actor,
                                     new_link_props(actor, citation=citation), allow_competing=True)
                return Relationship(id='', type='sibling', from_person_id=a, to_person_id=b)
            else:
                raise ValueError('type must be parent, child, spouse or sibling')
            if res['state'] == 'existing' and citation:
                self._cite(t, res['id'], actor, citation)
            rel = Relationship(id=res['id'], type=rel_type, from_person_id=a, to_person_id=b,
                               start_date=rel_data.get('startDate'), end_date=rel_data.get('endDate'))
            rel.state = res['state']
            return rel

        with self.driver.session(database=self.database) as session:
            return session.execute_write(tx)

    def get_relationships_for_person(self, person_id: str) -> List[Relationship]:
        """Get a person's direct links: parents, children and spouses"""
        with self.driver.session(database=self.database) as session:
            result = session.run("""
                MATCH (p:Person {id: $id})-[r:PARENT_OF|SPOUSE_OF]-(other:Person)
                RETURN r.id AS id, type(r) AS t, startNode(r).id AS fromId, endNode(r).id AS toId
                """, id=person_id)
            return [Relationship(id=rec['id'],
                                 type='parent' if rec['t'] == 'PARENT_OF' else 'spouse',
                                 from_person_id=rec['fromId'], to_person_id=rec['toId'])
                    for rec in result]

    def delete_relationship(self, rel_id: str, actor: Optional[str] = None) -> bool:
        """
        Remove a link. The person who added it can delete it while nobody else has vouched;
        a person on the link marks it disputed instead (see _remove_link).
        """
        def tx(t):
            try:
                self._remove_link(t, rel_id, actor)
                return True
            except ValueError as e:
                if str(e) == 'Link not found':
                    return False
                raise
        with self.driver.session(database=self.database) as session:
            return session.execute_write(tx)

    # ------------------------------------------------------------------
    # Link verification: confirm, reject, flag, cite, resolve competing parents
    # ------------------------------------------------------------------
    @staticmethod
    def _person_brief(node) -> Dict:
        return {'id': node['id'], 'name': f"{node.get('firstName') or ''} {node.get('lastName') or ''}".strip(),
                'birthday': node.get('birthday') or '', 'claimed': bool(node.get('claimedBy'))}

    def _link_rows(self, runner, where: str, **params) -> List[Dict]:
        """Describe every link matching `where` (binds a, r, b with a -> b)."""
        rows = runner.run(f"""
            MATCH (a:Person)-[r:{ALL_LINK_TYPES}]->(b:Person) WHERE {where}
            WITH a, r, b, type(r) AS t
            RETURN properties(r) AS props, t, a, b,
                   CASE WHEN t = 'PROPOSED_PARENT_OF'
                        THEN head([(cp:Person)-[x:PARENT_OF]->(b) WHERE x.slot = r.slot | cp]) END AS current,
                   CASE WHEN t CONTAINS 'PARENT' THEN {qualifying_vouchers('r', ['a'])}
                        ELSE {qualifying_vouchers('r', ['a', 'b'])} END AS qualifying
            """, **params)
        out = []
        for row in rows:
            props, t, a, b = row['props'], row['t'], row['a'], row['b']
            kind = 'parent' if 'PARENT' in t else 'spouse'
            state = 'active' if t in ACTIVE_TYPES else ('competing' if t == 'PROPOSED_PARENT_OF' else 'disputed')
            vouched = props.get('vouchedBy') or []
            ver = verification([a.get('claimedBy'), b.get('claimedBy')], vouched,
                               props.get('citation'), row['qualifying'])
            history = []
            for h in props.get('history') or []:
                try:
                    history.append(json.loads(h))
                except ValueError:
                    pass
            out.append({
                'id': props.get('id'), 'kind': kind, 'state': state,
                'verification': ver if state == 'active' else state,
                'support': ver,
                'from': self._person_brief(a), 'to': self._person_brief(b),
                'fromClaimedBy': a.get('claimedBy'), 'toClaimedBy': b.get('claimedBy'),
                'slot': props.get('slot'), 'status': props.get('status'),
                'vouchedBy': vouched, 'vouches': len(vouched), 'qualifyingVouches': row['qualifying'],
                'rejectedBy': props.get('rejectedBy') or [], 'flaggedBy': props.get('flaggedBy') or [],
                'citation': props.get('citation'), 'source': props.get('source'),
                'createdBy': props.get('createdBy'), 'createdAt': props.get('createdAt'),
                'history': history,
                'currentParent': self._person_brief(row['current']) if row['current'] else None,
            })
        return out

    def _link(self, runner, link_id: str) -> Dict:
        rows = self._link_rows(runner, 'r.id = $id', id=link_id)
        if not rows:
            raise ValueError('Link not found')
        return rows[0]

    @staticmethod
    def _public_link(link: Dict, user_id: Optional[str]) -> Dict:
        """What a user may see: counts instead of other users' ids."""
        out = {k: v for k, v in link.items()
               if k not in ('vouchedBy', 'rejectedBy', 'flaggedBy', 'fromClaimedBy', 'toClaimedBy', 'createdBy')}
        out['youVouched'] = user_id in link['vouchedBy']
        out['youFlagged'] = user_id in link['flaggedBy']
        out['youRejected'] = user_id in link['rejectedBy']
        out['flags'] = len(link['flaggedBy'])
        out['cited'] = bool(link['citation'])
        out['onYourProfile'] = user_id in (link['fromClaimedBy'], link['toClaimedBy'])
        out['addedByYou'] = link['createdBy'] == user_id
        for h in out['history']:
            h['by'] = 'you' if h.get('by') == user_id else ('someone' if h.get('by') else 'system')
        return out

    def _cite(self, tx, link_id: str, actor: Optional[str], citation: str):
        tx.run(f"""MATCH (:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]->(:Person)
                   SET r.citation = $citation, r.history = coalesce(r.history, []) + $event""",
               id=link_id, citation=citation, event=_event(actor, 'cited a source', citation)).consume()

    def reject_link_tx(self, tx, link_id: str, actor: str, note: Optional[str] = None):
        """A person on the link says it is wrong: move it out of the tree as disputed."""
        link = self._link(tx, link_id)
        if actor not in (link['fromClaimedBy'], link['toClaimedBy']):
            raise ValueError('Only the people on this link can reject it. You can flag it instead.')
        kind_type = {'parent': 'PARENT_OF', 'spouse': 'SPOUSE_OF'}[link['kind']]
        src_type = 'PROPOSED_PARENT_OF' if link['state'] == 'competing' else (
            kind_type if link['state'] == 'active' else None)
        self._retype(tx, link_id, DISPUTED_TYPE.get(src_type, DISPUTED_TYPE[kind_type]),
                     _event(actor, 'rejected', note),
                     ", r.rejectedBy = [u IN coalesce(r.rejectedBy, []) WHERE u <> $actor] + $actor, "
                     "r.vouchedBy = [u IN coalesce(r.vouchedBy, []) WHERE u <> $actor]",
                     actor=actor)

    def _link_action(self, fn, link_id: str, user_id: str) -> Dict:
        with self.driver.session(database=self.database) as session:
            session.execute_write(fn)
            return self._public_link(self._link(session, link_id), user_id)

    def confirm_link(self, link_id: str, user_id: str) -> Dict:
        """Vouch that a link is true."""
        def fn(tx):
            link = self._link(tx, link_id)
            if link['state'] == 'disputed':
                raise ValueError('This link was rejected. Restore it first.')
            self._vouch(tx, link_id, user_id, 'confirmed')
            tx.run(f"""MATCH (:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]->(:Person)
                       SET r.flaggedBy = [u IN coalesce(r.flaggedBy, []) WHERE u <> $u]""",
                   id=link_id, u=user_id).consume()
        return self._link_action(fn, link_id, user_id)

    def reject_link(self, link_id: str, user_id: str, note: Optional[str] = None) -> Dict:
        """
        Say a link is wrong. A person on the link disputes it (it leaves the tree but is
        kept, so it can be restored); anyone else flags it for the people on it.
        """
        def fn(tx):
            link = self._link(tx, link_id)
            if user_id in (link['fromClaimedBy'], link['toClaimedBy']):
                self.reject_link_tx(tx, link_id, user_id, note)
            else:
                tx.run(f"""MATCH (:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]->(:Person)
                           SET r.flaggedBy = CASE WHEN $u IN coalesce(r.flaggedBy, []) THEN r.flaggedBy
                                                  ELSE coalesce(r.flaggedBy, []) + $u END,
                               r.vouchedBy = [v IN coalesce(r.vouchedBy, []) WHERE v <> $u],
                               r.history = coalesce(r.history, []) + $event""",
                       id=link_id, u=user_id, event=_event(user_id, 'flagged', note)).consume()
        return self._link_action(fn, link_id, user_id)

    def restore_link(self, link_id: str, user_id: str) -> Dict:
        """Undo a rejection. Parents go back to their slot, or compete for it if it was filled since."""
        def fn(tx):
            link = self._link(tx, link_id)
            if link['state'] != 'disputed':
                raise ValueError('This link is not disputed')
            if user_id not in (link['fromClaimedBy'], link['toClaimedBy']) and user_id not in link['rejectedBy']:
                raise ValueError('Only the people on this link can restore it')
            event = _event(user_id, 'restored')
            clear = ", r.rejectedBy = [u IN coalesce(r.rejectedBy, []) WHERE u <> $actor]"
            if link['kind'] == 'spouse':
                dup = tx.run("""MATCH (:Person {id: $a})-[r:SPOUSE_OF]-(:Person {id: $b}) RETURN r.id AS id""",
                             a=link['from']['id'], b=link['to']['id']).single()
                if dup:
                    raise ValueError('These two are already linked as spouses')
                self._retype(tx, link_id, 'SPOUSE_OF', event, clear, actor=user_id)
            else:
                child, parent = link['to']['id'], link['from']['id']
                self._check_parent_link(tx, parent, child)
                rec = tx.run("""MATCH (c:Person {id: $c})
                                RETURN [(:Person)-[x:PARENT_OF]->(c) | x.slot] AS taken,
                                       EXISTS { (:Person {id: $p})-[:PARENT_OF]->(c) } AS already""",
                             c=child, p=parent).single()
                if rec['already']:
                    raise ValueError('This parent is already linked')
                # Back to its own slot; if someone was chosen for it meanwhile, it competes again.
                free = [s for s in ([link['slot']] if link['slot'] else [1, 2]) if s not in rec['taken']]
                if free:
                    self._retype(tx, link_id, 'PARENT_OF', event, clear + ", r.slot = $slot",
                                 actor=user_id, slot=free[0])
                else:
                    self._retype(tx, link_id, 'PROPOSED_PARENT_OF', event, clear, actor=user_id)
            self._vouch(tx, link_id, user_id, 'vouched')
        return self._link_action(fn, link_id, user_id)

    def cite_link(self, link_id: str, user_id: str, citation: str) -> Dict:
        citation = (citation or '').strip()
        if not citation:
            raise ValueError('Describe the source, for example "1952 marriage certificate"')
        return self._link_action(lambda tx: (self._link(tx, link_id), self._cite(tx, link_id, user_id, citation)),
                                 link_id, user_id)

    def _can_resolve(self, tx, child_id: str, user_id: str) -> bool:
        """The child decides; if the child has no account, their current parents or descendants do."""
        return tx.run("""
            MATCH (c:Person {id: $child})
            RETURN c.claimedBy = $u
                OR (c.claimedBy IS NULL AND (
                      EXISTS { (:Person {claimedBy: $u})-[:PARENT_OF]->(c) }
                   OR EXISTS { (c)-[:PARENT_OF*1..12]->(:Person {claimedBy: $u}) })) AS ok""",
                      child=child_id, u=user_id).single()['ok'] is True

    def resolve_competing(self, link_id: str, user_id: str, keep: str) -> Dict:
        """
        Choose between a competing parent (link_id, a PROPOSED_PARENT_OF link) and the parent
        currently in that slot. keep = 'proposed' or 'current'. The loser becomes disputed.
        """
        if keep not in ('proposed', 'current'):
            raise ValueError("keep must be 'proposed' or 'current'")

        def fn(tx):
            link = self._link(tx, link_id)
            if link['state'] != 'competing':
                raise ValueError('This link is not a competing parent')
            child = link['to']['id']
            if not self._can_resolve(tx, child, user_id):
                raise ValueError('Only the child, or their parents or descendants if the child has no '
                                 'account, can choose between parents')
            slot = link['slot']
            current = tx.run("""MATCH (:Person)-[r:PARENT_OF {slot: $slot}]->(:Person {id: $c}) RETURN r.id AS id""",
                             slot=slot, c=child).single()
            if keep == 'current':
                self._retype(tx, link_id, 'DISPUTED_PARENT_OF', _event(user_id, 'not chosen as parent'),
                             ", r.rejectedBy = coalesce(r.rejectedBy, []) + $actor", actor=user_id)
                if current:
                    self._vouch(tx, current['id'], user_id, 'chosen over a competing parent')
                return
            if current:
                self._retype(tx, current['id'], 'DISPUTED_PARENT_OF', _event(user_id, 'replaced by a competing parent'),
                             ", r.rejectedBy = coalesce(r.rejectedBy, []) + $actor", actor=user_id)
            self._check_parent_link(tx, link['from']['id'], child)
            self._retype(tx, link_id, 'PARENT_OF', _event(user_id, 'chosen as parent'), ", r.slot = $slot",
                         slot=slot)
            self._vouch(tx, link_id, user_id, 'vouched')
        return self._link_action(fn, link_id, user_id)

    def get_link(self, link_id: str, user_id: Optional[str]) -> Dict:
        with self.driver.session(database=self.database) as session:
            return self._public_link(self._link(session, link_id), user_id)

    def review_links(self, user_id: str) -> Dict:
        """Everything waiting on this user: links to answer, competing parents, disputes, flags, merges."""
        with self.driver.session(database=self.database) as session:
            me = session.run("MATCH (p:Person {claimedBy: $u}) RETURN p.id AS id LIMIT 1", u=user_id).single()
            if not me:
                return {'error': 'You have not claimed a profile yet'}
            pid = me['id']
            mine = self._link_rows(session, 'a.id = $p OR b.id = $p', p=pid)
            competing = self._link_rows(session, """type(r) = 'PROPOSED_PARENT_OF' AND b.id <> $p AND
                b.claimedBy IS NULL AND (EXISTS { (:Person {id: $p})-[:PARENT_OF]->(b) }
                                         OR EXISTS { (b)-[:PARENT_OF*1..12]->(:Person {id: $p}) })""", p=pid)
            suggestions = self.find_merge_suggestions(pid, user_id)

        pub = lambda l: self._public_link(l, user_id)
        to_answer = [pub(l) for l in mine if l['state'] == 'active'
                     and user_id not in l['vouchedBy'] and user_id not in l['rejectedBy']]
        compete = [pub(l) for l in mine + competing if l['state'] == 'competing' and l['to']['id'] in
                   ({pid} | {x['to']['id'] for x in competing})]
        return {
            'personId': pid,
            'toAnswer': to_answer,
            'competing': compete,
            'flagged': [pub(l) for l in mine if l['state'] == 'active' and l['flaggedBy']],
            'disputed': [pub(l) for l in mine if l['state'] == 'disputed'],
            'mergeSuggestions': suggestions,
            'summary': {v: sum(1 for l in mine if l['verification'] == v)
                        for v in ('confirmed', 'pending', 'unverified', 'competing', 'disputed')},
        }

    # ------------------------------------------------------------------
    # Duplicate people: suggest, never merge automatically
    # ------------------------------------------------------------------
    def find_merge_suggestions(self, person_id: str, user_id: Optional[str] = None) -> List[Dict]:
        """
        Possible duplicates of this person or their ancestors and descendants: same name, and
        either the same birthday or a shared parent, child or spouse. Pairs that someone said
        are different people, pairs with two different birthdays, two claimed profiles, and
        placeholder names ("Unknown ...") are skipped.
        """
        with self.driver.session(database=self.database) as session:
            rows = session.run(f"""
                MATCH (me:Person {{id: $id}})
                CALL (me) {{
                    MATCH (me)-[:PARENT_OF*0..{MAX_DEPTH}]->(x:Person) RETURN x
                    UNION
                    MATCH (x:Person)-[:PARENT_OF*1..{MAX_DEPTH}]->(me) RETURN x
                }}
                WITH DISTINCT x
                WHERE NOT toLower(coalesce(x.firstName, '')) STARTS WITH 'unknown' AND coalesce(x.firstName, '') <> ''
                MATCH (y:Person)
                WHERE y.id <> x.id
                  AND toLower(y.firstName) = toLower(x.firstName)
                  AND toLower(coalesce(y.lastName, '')) = toLower(coalesce(x.lastName, ''))
                  AND NOT EXISTS {{ (x)-[:NOT_SAME_AS]-(y) }}
                  AND NOT (x.claimedBy IS NOT NULL AND y.claimedBy IS NOT NULL)
                  AND NOT (coalesce(x.birthday, '') <> '' AND coalesce(y.birthday, '') <> '' AND x.birthday <> y.birthday)
                WITH x, y,
                     coalesce(x.birthday, '') <> '' AND x.birthday = y.birthday AS sameBirthday,
                     [(x)<-[:PARENT_OF]-(q:Person)-[:PARENT_OF]->(y) | q.firstName + ' ' + coalesce(q.lastName, '')] AS parents,
                     [(x)-[:SPOUSE_OF]-(q:Person)-[:SPOUSE_OF]-(y) | q.firstName + ' ' + coalesce(q.lastName, '')] AS spouses,
                     [(x)-[:PARENT_OF]->(q:Person)<-[:PARENT_OF]-(y) | q.firstName + ' ' + coalesce(q.lastName, '')] AS children
                WHERE sameBirthday OR size(parents) + size(spouses) + size(children) > 0
                RETURN x, y, sameBirthday, parents, spouses, children,
                       COUNT {{ (x)-[:PARENT_OF|SPOUSE_OF]-() }} AS xLinks,
                       COUNT {{ (y)-[:PARENT_OF|SPOUSE_OF]-() }} AS yLinks
                """, id=person_id).data()

        seen, out = set(), []
        for r in rows:
            x, y = r['x'], r['y']
            pair = tuple(sorted((x['id'], y['id'])))
            if pair in seen:
                continue
            seen.add(pair)
            # Keep the claimed profile, else the better-connected one.
            keep, other = (x, y)
            if y.get('claimedBy') or (not x.get('claimedBy') and r['yLinks'] > r['xLinks']):
                keep, other = (y, x)
            reasons = []
            if r['sameBirthday']:
                reasons.append(f"same birthday ({x['birthday']})")
            reasons += [f"both children of {n}" for n in r['parents']]
            reasons += [f"both married to {n}" for n in r['spouses']]
            reasons += [f"both parents of {n}" for n in r['children']]
            out.append({
                'keep': {**self._person_brief(keep), 'links': r['xLinks'] if keep is x else r['yLinks'],
                         'isYou': bool(user_id) and keep.get('claimedBy') == user_id},
                'duplicate': {**self._person_brief(other), 'links': r['yLinks'] if keep is x else r['xLinks']},
                'reasons': reasons,
            })
        return out

    def dismiss_merge(self, a: str, b: str, user_id: str) -> Dict:
        """Record that two people are different, so they are not suggested again."""
        with self.driver.session(database=self.database) as session:
            rec = session.run("""MATCH (x:Person {id: $a}), (y:Person {id: $b})
                                 MERGE (x)-[n:NOT_SAME_AS]-(y)
                                 ON CREATE SET n.by = $u, n.at = $at
                                 RETURN n""", a=a, b=b, u=user_id, at=_now()).single()
            if not rec:
                raise ValueError('Person not found')
        return {'success': True}

    def merge_persons(self, keep_id: str, duplicate_id: str, user_id: Optional[str]) -> Dict:
        """
        Merge a duplicate into the kept person after someone approved it. Profile fields the kept
        person lacks are filled in; every link moves over with its vouches, sources and history.
        Claimed profiles: only their owner may approve, and two claimed profiles never merge.
        """
        if keep_id == duplicate_id:
            raise ValueError('Choose two different people')

        def fn(tx):
            rec = tx.run("""MATCH (k:Person {id: $k}), (d:Person {id: $d}) RETURN k, d""",
                         k=keep_id, d=duplicate_id).single()
            if not rec:
                raise ValueError('Person not found')
            keep, dup = rec['k'], rec['d']
            if keep.get('claimedBy') and dup.get('claimedBy'):
                raise ValueError('Both people have accounts, so they cannot be merged')
            if dup.get('claimedBy'):  # always keep the claimed profile
                keep, dup = dup, keep
            owner = keep.get('claimedBy')
            if owner and user_id and owner != user_id:
                raise ValueError(f"Only {keep.get('firstName')} can approve merging into their profile")
            k_id, d_id = keep['id'], dup['id']

            def load(m):
                m = m or '{}'
                try:
                    return json.loads(m) if isinstance(m, str) else dict(m)
                except ValueError:
                    return {}
            misc = {**load(dup.get('misc')), **load(keep.get('misc'))}
            misc['mergedFrom'] = (misc.get('mergedFrom') or []) + [
                {'id': d_id, 'name': f"{dup.get('firstName', '')} {dup.get('lastName', '')}".strip(),
                 'at': _now(), 'by': user_id}]
            tx.run("""
                MATCH (p:Person {id: $k})
                SET p.location = CASE WHEN coalesce(p.location, '') = '' THEN $location ELSE p.location END,
                    p.birthday = CASE WHEN coalesce(p.birthday, '') = '' THEN $birthday ELSE p.birthday END,
                    p.birthDate = coalesce(p.birthDate, $birthDate), p.deathDate = coalesce(p.deathDate, $deathDate),
                    p.gender = coalesce(p.gender, $gender), p.photoUrl = coalesce(p.photoUrl, $photoUrl),
                    p.bio = coalesce(p.bio, $bio), p.misc = $misc,
                    p.deceased = coalesce(p.deceased, false) OR coalesce($deceased, false),
                    """ + ', '.join(f"p.{k} = CASE WHEN coalesce(p.{k}, '') = '' THEN $details.{k} ELSE p.{k} END"
                                 for k in DETAIL_PROPS),
                   k=k_id, location=dup.get('location') or '', birthday=dup.get('birthday') or '',
                   birthDate=dup.get('birthDate'), deathDate=dup.get('deathDate'), gender=dup.get('gender'),
                   photoUrl=dup.get('photoUrl'), bio=dup.get('bio'), misc=json.dumps(misc),
                   details={k: dup.get(k) for k in DETAIL_PROPS}, deceased=is_deceased(dup)).consume()

            edges = tx.run(f"""
                MATCH (d:Person {{id: $d}})-[r:{ALL_LINK_TYPES}]-(o:Person)
                RETURN type(r) AS t, startNode(r) = d AS outgoing, o.id AS other, properties(r) AS props""",
                           d=d_id).data()
            tx.run(f"MATCH (d:Person {{id: $d}})-[r:{ALL_LINK_TYPES}]-() DELETE r", d=d_id).consume()
            moved, skipped = 0, []
            for e in edges:
                other = e['other']
                if other in (k_id, d_id):
                    continue
                props = dict(e['props'])
                props['history'] = (props.get('history') or []) + [_event(user_id, 'moved during merge', d_id)]
                try:
                    if e['t'] == 'PARENT_OF':
                        child, parent = (other, k_id) if e['outgoing'] else (k_id, other)
                        res = self._add_parent(tx, child, parent, props.get('slot'), user_id, props,
                                               allow_competing=True)
                    elif e['t'] == 'SPOUSE_OF':
                        res = self._add_spouse(tx, k_id, other, props.get('status') or 'current', user_id, props)
                    else:
                        a_, b_ = (k_id, other) if e['outgoing'] else (other, k_id)
                        self._create_link(tx, e['t'], a_, b_, props)
                        res = {'state': 'linked'}
                    if res['state'] == 'existing':  # same link on both: keep everyone's vouches
                        tx.run(f"""MATCH (:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]->(:Person)
                                   SET r.vouchedBy = coalesce(r.vouchedBy, []) +
                                         [u IN $v WHERE NOT u IN coalesce(r.vouchedBy, [])],
                                       r.citation = coalesce(r.citation, $citation),
                                       r.history = coalesce(r.history, []) + $history""",
                               id=res['id'], v=props.get('vouchedBy') or [], citation=props.get('citation'),
                               history=props['history']).consume()
                    moved += 1
                except ValueError as err:
                    skipped.append(f"{e['t']} with {other}: {err}")
            tx.run("MATCH (p:Person {id: $d}) DETACH DELETE p", d=d_id).consume()
            return {'success': True, 'keptId': k_id, 'removedId': d_id, 'linksMoved': moved,
                    **({'skippedLinks': skipped} if skipped else {})}

        with self.driver.session(database=self.database) as session:
            return session.execute_write(fn)

    def merge_duplicate_nodes(self, person_id: str) -> Dict:
        """Kept for old callers: returns suggestions. Merging needs someone's approval (merge_persons)."""
        suggestions = self.find_merge_suggestions(person_id)
        return {'message': f'{len(suggestions)} possible duplicate(s) to review', 'merged': 0,
                'suggestions': suggestions}

    def collapse_tree(self, person_id: str) -> Dict:
        """Kept for old callers: returns suggestions for the person's whole line, merges nothing."""
        return self.merge_duplicate_nodes(person_id)

    # User operations
    def create_user(self, user_data: dict) -> User:
        """Create a new user"""
        with self.driver.session(database=self.database) as session:
            user_id = str(uuid.uuid4())
            created_at = datetime.utcnow().isoformat()

            # Hash the password
            password_hash = User.hash_password(user_data['password'])

            query = """
            CREATE (u:User {
                id: $id,
                email: $email,
                passwordHash: $passwordHash,
                firstName: $firstName,
                lastName: $lastName,
                birthday: $birthday,
                phone: $phone,
                phoneVerified: $phoneVerified,
                emailVerified: $emailVerified,
                createdAt: $createdAt
            })
            RETURN u
            """

            result = session.run(
                query,
                id=user_id,
                email=user_data['email'],
                passwordHash=password_hash,
                firstName=user_data['firstName'],
                lastName=user_data['lastName'],
                birthday=user_data['birthday'],
                phone=user_data.get('phone'),
                phoneVerified=user_data.get('phoneVerified', False),
                emailVerified=user_data.get('emailVerified', True),
                createdAt=created_at
            )

            record = result.single()
            if record:
                node = record['u']
                return User(
                    id=node['id'],
                    email=node.get('email') or '',
                    password_hash=node.get('passwordHash'),
                    first_name=node['firstName'],
                    last_name=node['lastName'],
                    birthday=node.get('birthday'),
                    phone=node.get('phone'),
                    phone_verified=node.get('phoneVerified', False),
                    email_verified=node.get('emailVerified', True),
                    created_at=node['createdAt']
                )

    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get a user by email"""
        with self.driver.session(database=self.database) as session:
            query = "MATCH (u:User {email: $email}) RETURN u"
            result = session.run(query, email=email)
            record = result.single()
            if record:
                node = record['u']
                return User(
                    id=node['id'],
                    email=node.get('email') or '',
                    password_hash=node.get('passwordHash'),
                    first_name=node['firstName'],
                    last_name=node['lastName'],
                    birthday=node.get('birthday'),
                    phone=node.get('phone'),
                    phone_verified=node.get('phoneVerified', False),
                    email_verified=node.get('emailVerified', True),
                    created_at=node.get('createdAt')
                )
            return None

    def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get a user by ID"""
        with self.driver.session(database=self.database) as session:
            query = "MATCH (u:User {id: $userId}) RETURN u"
            result = session.run(query, userId=user_id)
            record = result.single()
            if record:
                node = record['u']
                return User(
                    id=node['id'],
                    email=node.get('email') or '',
                    password_hash=node.get('passwordHash'),
                    first_name=node['firstName'],
                    last_name=node['lastName'],
                    birthday=node.get('birthday'),
                    phone=node.get('phone'),
                    phone_verified=node.get('phoneVerified', False),
                    email_verified=node.get('emailVerified', True),
                    created_at=node.get('createdAt')
                )
            return None

    def authenticate_user(self, email: str, password: str) -> Optional[User]:
        """Authenticate a user by email and password"""
        user = self.get_user_by_email(email)
        if user and user.password_hash and User.verify_password(password, user.password_hash):  # Google-only accounts have none
            return user
        return None

    # Node claiming operations
    def claim_node(self, user_id: str, claim_data: dict) -> Optional[Dict]:
        """
        Claim a person node if the user's data matches
        Returns the claimed person node or error information
        """
        with self.driver.session(database=self.database) as session:
            # Get the user
            user_query = "MATCH (u:User {id: $userId}) RETURN u"
            user_result = session.run(user_query, userId=user_id)
            user_record = user_result.single()

            if not user_record:
                return {'error': 'User not found'}

            user_node = user_record['u']

            # Build query to find matching person
            # Match by firstName, lastName, birthday, and parents
            query = """
            MATCH (p:Person)
            WHERE p.firstName = $firstName
              AND p.lastName = $lastName
              AND p.birthday = $birthday
              AND (
                CASE WHEN $parent1 IS NULL
                     THEN NOT EXISTS { (:Person)-[:PARENT_OF {slot: 1}]->(p) }
                     ELSE EXISTS { (:Person {id: $parent1})-[:PARENT_OF {slot: 1}]->(p) } END
              )
              AND (
                CASE WHEN $parent2 IS NULL
                     THEN NOT EXISTS { (:Person)-[:PARENT_OF {slot: 2}]->(p) }
                     ELSE EXISTS { (:Person {id: $parent2})-[:PARENT_OF {slot: 2}]->(p) } END
              )
              AND p.claimedBy IS NULL
            RETURN p
            LIMIT 1
            """

            result = session.run(
                query,
                firstName=user_node['firstName'],
                lastName=user_node['lastName'],
                birthday=user_node.get('birthday'),
                parent1=claim_data.get('parent1'),
                parent2=claim_data.get('parent2')
            )

            record = result.single()
            if not record:
                return {'error': 'No matching unclaimed person found'}

            # Claim the node
            person_node = record['p']
            update_query = """
            MATCH (p:Person {id: $personId})
            SET p.claimedBy = $userId
            RETURN p
            """

            update_result = session.run(
                update_query,
                personId=person_node['id'],
                userId=user_id
            )

            updated_record = update_result.single()
            if updated_record:
                person_node_id = person_node['id']

                # Possible duplicates are suggested, never merged automatically
                claimed_person = self._fetch_person(session, person_node_id)

                if claimed_person:
                    return {
                        'success': True,
                        'person': claimed_person.to_dict(),
                        'mergeSuggestions': self.find_merge_suggestions(person_node_id, user_id)
                    }

            return {'error': 'Failed to claim node'}

    # Parent claim operations
    def create_parent_claim(self, user_id: str, requester_person_id: str, requested_parent_id: str, parent_slot: int) -> Optional[ParentClaim]:
        """
        Create a parent claim request
        User requests that a person be their parent (in slot 1 or 2)
        """
        with self.driver.session(database=self.database) as session:
            # Verify both persons exist
            verify_query = """
            MATCH (requester:Person {id: $requesterId})
            MATCH (parent:Person {id: $parentId})
            RETURN requester, parent
            """
            verify_result = session.run(verify_query, requesterId=requester_person_id, parentId=requested_parent_id)
            if not verify_result.single():
                return None

            # Check if claim already exists
            existing_query = """
            MATCH (c:ParentClaim)
            WHERE c.requesterId = $requesterId
              AND c.targetId = $targetId
              AND c.parentSlot = $slot
              AND c.claimType = 'child_to_parent'
              AND c.status = 'pending'
            RETURN c
            """
            existing = session.run(existing_query, requesterId=requester_person_id, targetId=requested_parent_id, slot=parent_slot)
            if existing.single():
                return None  # Claim already exists

            claim_id = str(uuid.uuid4())
            created_at = datetime.utcnow().isoformat()

            query = """
            CREATE (c:ParentClaim {
                id: $id,
                requesterId: $requesterId,
                targetId: $targetId,
                parentSlot: $parentSlot,
                claimType: $claimType,
                status: 'pending',
                requesterUserId: $requesterUserId,
                createdAt: $createdAt
            })
            RETURN c
            """

            result = session.run(
                query,
                id=claim_id,
                requesterId=requester_person_id,
                targetId=requested_parent_id,
                parentSlot=parent_slot,
                claimType='child_to_parent',
                requesterUserId=user_id,
                createdAt=created_at
            )

            record = result.single()
            if record:
                node = record['c']
                return ParentClaim(
                    id=node['id'],
                    requester_id=node['requesterId'],
                    target_id=node['targetId'],
                    parent_slot=node['parentSlot'],
                    claim_type=node['claimType'],
                    status=node['status'],
                    requester_user_id=node['requesterUserId'],
                    created_at=node['createdAt']
                )

    def get_pending_parent_claims(self, person_id: str) -> List[ParentClaim]:
        """Get all pending parent claims for a person (where they are the requested parent)"""
        with self.driver.session(database=self.database) as session:
            query = """
            MATCH (c:ParentClaim {targetId: $personId, claimType: 'child_to_parent', status: 'pending'})
            RETURN c
            ORDER BY c.createdAt DESC
            """
            result = session.run(query, personId=person_id)
            claims = []
            for record in result:
                node = record['c']
                claims.append(ParentClaim(
                    id=node['id'],
                    requester_id=node['requesterId'],
                    target_id=node['targetId'],
                    parent_slot=node['parentSlot'],
                    claim_type=node['claimType'],
                    status=node['status'],
                    requester_user_id=node['requesterUserId'],
                    created_at=node['createdAt'],
                    resolved_at=node.get('resolvedAt')
                ))
            return claims

    def accept_parent_claim(self, claim_id: str, parent_user_id: str) -> Dict:
        """
        Accept a parent claim request
        Updates the child's parent field and triggers merge
        """
        with self.driver.session(database=self.database) as session:
            # Get the claim
            get_claim_query = "MATCH (c:ParentClaim {id: $claimId}) RETURN c"
            claim_result = session.run(get_claim_query, claimId=claim_id)
            claim_record = claim_result.single()

            if not claim_record:
                return {'error': 'Claim not found'}

            claim_node = claim_record['c']

            if claim_node['status'] != 'pending':
                return {'error': 'Claim already resolved'}

            # Verify the parent owns the requested parent node
            verify_query = """
            MATCH (parent:Person {id: $parentId})
            MATCH (u:User {id: $userId})
            WHERE parent.claimedBy = u.id
            RETURN parent
            """
            verify_result = session.run(verify_query, parentId=claim_node['targetId'], userId=parent_user_id)
            if not verify_result.single():
                return {'error': 'You do not own this parent node'}

            # Link parent -> child in the requested slot
            try:
                def link(tx):
                    res = self._set_parent(tx, claim_node['requesterId'], claim_node['targetId'],
                                           int(claim_node['parentSlot']), parent_user_id)
                    if res:
                        self._vouch(tx, res['id'], claim_node.get('requesterUserId'), 'requested this link')
                session.execute_write(link)
            except ValueError as e:
                return {'error': str(e)}

            # Mark claim as accepted
            resolved_at = datetime.utcnow().isoformat()
            update_claim_query = """
            MATCH (c:ParentClaim {id: $claimId})
            SET c.status = 'accepted', c.resolvedAt = $resolvedAt
            RETURN c
            """
            session.run(update_claim_query, claimId=claim_id, resolvedAt=resolved_at)

            # Trigger merge for both child and parent
            child_merge = self.merge_duplicate_nodes(claim_node['requesterId'])  # suggestions only
            parent_merge = self.merge_duplicate_nodes(claim_node['targetId'])

            return {
                'success': True,
                'message': 'Parent claim accepted',
                'childMerge': child_merge,
                'parentMerge': parent_merge
            }

    def reject_parent_claim(self, claim_id: str, parent_user_id: str) -> Dict:
        """Reject a parent claim request"""
        with self.driver.session(database=self.database) as session:
            # Get the claim
            get_claim_query = "MATCH (c:ParentClaim {id: $claimId}) RETURN c"
            claim_result = session.run(get_claim_query, claimId=claim_id)
            claim_record = claim_result.single()

            if not claim_record:
                return {'error': 'Claim not found'}

            claim_node = claim_record['c']

            if claim_node['status'] != 'pending':
                return {'error': 'Claim already resolved'}

            # Verify the parent owns the requested parent node
            verify_query = """
            MATCH (parent:Person {id: $parentId})
            MATCH (u:User {id: $userId})
            WHERE parent.claimedBy = u.id
            RETURN parent
            """
            verify_result = session.run(verify_query, parentId=claim_node['targetId'], userId=parent_user_id)
            if not verify_result.single():
                return {'error': 'You do not own this parent node'}

            # Mark claim as rejected
            resolved_at = datetime.utcnow().isoformat()
            update_claim_query = """
            MATCH (c:ParentClaim {id: $claimId})
            SET c.status = 'rejected', c.resolvedAt = $resolvedAt
            RETURN c
            """
            session.run(update_claim_query, claimId=claim_id, resolvedAt=resolved_at)

            return {'success': True, 'message': 'Parent claim rejected'}

    def create_child_claim(self, user_id: str, requester_parent_id: str, requested_child_id: str, parent_slot: int) -> Optional[ParentClaim]:
        """
        Create a child claim request (parent claiming a child)
        Parent requests that a person be their child
        """
        with self.driver.session(database=self.database) as session:
            # Verify both persons exist
            verify_query = """
            MATCH (requester:Person {id: $requesterId})
            MATCH (child:Person {id: $childId})
            RETURN requester, child
            """
            verify_result = session.run(verify_query, requesterId=requester_parent_id, childId=requested_child_id)
            if not verify_result.single():
                return None

            # Check if claim already exists
            existing_query = """
            MATCH (c:ParentClaim)
            WHERE c.requesterId = $requesterId
              AND c.targetId = $targetId
              AND c.parentSlot = $slot
              AND c.claimType = 'parent_to_child'
              AND c.status = 'pending'
            RETURN c
            """
            existing = session.run(existing_query, requesterId=requester_parent_id, targetId=requested_child_id, slot=parent_slot)
            if existing.single():
                return None  # Claim already exists

            claim_id = str(uuid.uuid4())
            created_at = datetime.utcnow().isoformat()

            query = """
            CREATE (c:ParentClaim {
                id: $id,
                requesterId: $requesterId,
                targetId: $targetId,
                parentSlot: $parentSlot,
                claimType: $claimType,
                status: 'pending',
                requesterUserId: $requesterUserId,
                createdAt: $createdAt
            })
            RETURN c
            """

            result = session.run(
                query,
                id=claim_id,
                requesterId=requester_parent_id,
                targetId=requested_child_id,
                parentSlot=parent_slot,
                claimType='parent_to_child',
                requesterUserId=user_id,
                createdAt=created_at
            )

            record = result.single()
            if record:
                node = record['c']
                return ParentClaim(
                    id=node['id'],
                    requester_id=node['requesterId'],
                    target_id=node['targetId'],
                    parent_slot=node['parentSlot'],
                    claim_type=node['claimType'],
                    status=node['status'],
                    requester_user_id=node['requesterUserId'],
                    created_at=node['createdAt']
                )

    def get_pending_child_claims(self, person_id: str) -> List[ParentClaim]:
        """Get all pending child claims for a person (where they are the requested child)"""
        with self.driver.session(database=self.database) as session:
            query = """
            MATCH (c:ParentClaim {targetId: $personId, claimType: 'parent_to_child', status: 'pending'})
            RETURN c
            ORDER BY c.createdAt DESC
            """
            result = session.run(query, personId=person_id)
            claims = []
            for record in result:
                node = record['c']
                claims.append(ParentClaim(
                    id=node['id'],
                    requester_id=node['requesterId'],
                    target_id=node['targetId'],
                    parent_slot=node['parentSlot'],
                    claim_type=node['claimType'],
                    status=node['status'],
                    requester_user_id=node['requesterUserId'],
                    created_at=node['createdAt'],
                    resolved_at=node.get('resolvedAt')
                ))
            return claims

    def accept_child_claim(self, claim_id: str, child_user_id: str) -> Dict:
        """
        Accept a child claim request (parent claiming child)
        Updates the child's parent field and parent's children list, then triggers merge
        """
        with self.driver.session(database=self.database) as session:
            # Get the claim
            get_claim_query = "MATCH (c:ParentClaim {id: $claimId}) RETURN c"
            claim_result = session.run(get_claim_query, claimId=claim_id)
            claim_record = claim_result.single()

            if not claim_record:
                return {'error': 'Claim not found'}

            claim_node = claim_record['c']

            if claim_node['status'] != 'pending':
                return {'error': 'Claim already resolved'}

            # Verify the child owns the requested child node
            verify_query = """
            MATCH (child:Person {id: $childId})
            MATCH (u:User {id: $userId})
            WHERE child.claimedBy = u.id
            RETURN child
            """
            verify_result = session.run(verify_query, childId=claim_node['targetId'], userId=child_user_id)
            if not verify_result.single():
                return {'error': 'You do not own this child node'}

            # Link parent -> child in the requested slot
            try:
                def link(tx):
                    res = self._set_parent(tx, claim_node['targetId'], claim_node['requesterId'],
                                           int(claim_node['parentSlot']), child_user_id)
                    if res:
                        self._vouch(tx, res['id'], claim_node.get('requesterUserId'), 'requested this link')
                session.execute_write(link)
            except ValueError as e:
                return {'error': str(e)}

            # Mark claim as accepted
            resolved_at = datetime.utcnow().isoformat()
            update_claim_query = """
            MATCH (c:ParentClaim {id: $claimId})
            SET c.status = 'accepted', c.resolvedAt = $resolvedAt
            RETURN c
            """
            session.run(update_claim_query, claimId=claim_id, resolvedAt=resolved_at)

            # Trigger merge for both child and parent
            child_merge = self.merge_duplicate_nodes(claim_node['targetId'])  # suggestions only
            parent_merge = self.merge_duplicate_nodes(claim_node['requesterId'])

            return {
                'success': True,
                'message': 'Child claim accepted',
                'childMerge': child_merge,
                'parentMerge': parent_merge
            }

    def reject_child_claim(self, claim_id: str, child_user_id: str) -> Dict:
        """Reject a child claim request"""
        with self.driver.session(database=self.database) as session:
            # Get the claim
            get_claim_query = "MATCH (c:ParentClaim {id: $claimId}) RETURN c"
            claim_result = session.run(get_claim_query, claimId=claim_id)
            claim_record = claim_result.single()

            if not claim_record:
                return {'error': 'Claim not found'}

            claim_node = claim_record['c']

            if claim_node['status'] != 'pending':
                return {'error': 'Claim already resolved'}

            # Verify the child owns the requested child node
            verify_query = """
            MATCH (child:Person {id: $childId})
            MATCH (u:User {id: $userId})
            WHERE child.claimedBy = u.id
            RETURN child
            """
            verify_result = session.run(verify_query, childId=claim_node['targetId'], userId=child_user_id)
            if not verify_result.single():
                return {'error': 'You do not own this child node'}

            # Mark claim as rejected
            resolved_at = datetime.utcnow().isoformat()
            update_claim_query = """
            MATCH (c:ParentClaim {id: $claimId})
            SET c.status = 'rejected', c.resolvedAt = $resolvedAt
            RETURN c
            """
            session.run(update_claim_query, claimId=claim_id, resolvedAt=resolved_at)

            return {'success': True, 'message': 'Child claim rejected'}

    # ------------------------------------------------------------------
    # Relationship queries (all derived from PARENT_OF and SPOUSE_OF edges)
    # ------------------------------------------------------------------
    def _exists(self, session, person_id: str) -> bool:
        return session.run("MATCH (p:Person {id: $id}) RETURN count(p) AS c",
                           id=person_id).single()['c'] > 0

    def _hidden_ids(self, user_id: Optional[str], person_id: str, rel_type: str) -> set:
        if not user_id:
            return set()
        return {h['hiddenPersonId'] for h in self.get_hidden_relationships(user_id)
                if h['personId'] == person_id and h['relationshipType'] == rel_type}

    def _ids(self, session, query: str, **params) -> List[str]:
        return [r['id'] for r in session.run(query, **params)]

    def return_parent(self, person_id: str, user_id: Optional[str] = None) -> Dict:
        """
        Return parent IDs for a given person, filtering hidden relationships

        Args:
            person_id: Person to get parents for
            user_id: User requesting the data (for filtering hidden relationships)
        """
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            slots = {r['slot']: r['id'] for r in session.run(
                "MATCH (par:Person)-[r:PARENT_OF]->(:Person {id: $id}) RETURN par.id AS id, r.slot AS slot",
                id=person_id)}
        hidden = self._hidden_ids(user_id, person_id, 'parent')
        return {
            'parent1': None if slots.get(1) in hidden else slots.get(1),
            'parent2': None if slots.get(2) in hidden else slots.get(2),
        }

    def return_child(self, person_id: str, user_id: Optional[str] = None) -> Dict:
        """
        Return child IDs for a given person, filtering hidden relationships

        Args:
            person_id: Person to get children for
            user_id: User requesting the data (for filtering hidden relationships)
        """
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            children = self._ids(session,
                                 "MATCH (:Person {id: $id})-[:PARENT_OF]->(c:Person) RETURN c.id AS id",
                                 id=person_id)
        hidden = self._hidden_ids(user_id, person_id, 'child')
        return {'children': [c for c in children if c not in hidden]}

    def _sibling_groups(self, session, person_id: str) -> Dict[str, List[str]]:
        """
        Split everyone who shares a parent with this person into:
          full: shares both parents (or, when each has only one known parent, that parent)
          half: shares exactly one parent and the other parent differs or is unknown
        """
        full, half = [], []
        for r in session.run("""
            MATCH (p:Person {id: $id})<-[:PARENT_OF]-(par:Person)-[:PARENT_OF]->(s:Person)
            WHERE s <> p
            WITH p, s, count(DISTINCT par) AS shared
            RETURN s.id AS id, shared,
                   COUNT { (:Person)-[:PARENT_OF]->(p) } AS mine,
                   COUNT { (:Person)-[:PARENT_OF]->(s) } AS theirs
            """, id=person_id):
            if r['shared'] == 2 or (r['mine'] == 1 and r['theirs'] == 1):
                full.append(r['id'])
            else:
                half.append(r['id'])
        return {'full': full, 'half': half}

    def return_siblings(self, person_id: str) -> Dict:
        """Full siblings: share both parents"""
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            return {'siblings': self._sibling_groups(session, person_id)['full']}

    def return_half_siblings(self, person_id: str) -> Dict:
        """Half-siblings: share exactly one parent"""
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            return {'halfSiblings': self._sibling_groups(session, person_id)['half']}

    def return_step_siblings(self, person_id: str) -> Dict:
        """
        Step-siblings: children of a parent's spouse (current or previous)
        who share no parent with this person
        """
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            return {'stepSiblings': self._ids(session, """
                MATCH (p:Person {id: $id})<-[:PARENT_OF]-(:Person)-[:SPOUSE_OF]-(sp:Person)-[:PARENT_OF]->(s:Person)
                WHERE s <> p
                  AND NOT EXISTS { MATCH (x:Person)-[:PARENT_OF]->(p) WHERE (x)-[:PARENT_OF]->(s) }
                RETURN DISTINCT s.id AS id""", id=person_id)}

    def return_grandparents(self, person_id: str, depth: int) -> Dict:
        """
        Return ancestors at a specific generation depth
        depth = 1: grandparents (parents of parents)
        depth = 2: great-grandparents (parents of parents of parents)
        etc.
        Returns dict with ancestors array
        """
        if depth < 1:
            return {'error': 'Depth must be at least 1'}
        hops = int(depth) + 1
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            ancestors = self._ids(session, f"""
                MATCH (a:Person)-[:PARENT_OF*{hops}]->(:Person {{id: $id}})
                RETURN DISTINCT a.id AS id""", id=person_id)
        return {'ancestors': ancestors, 'depth': depth}

    def return_descendants(self, person_id: str, depth: int = 1) -> Dict:
        """depth = 1: grandchildren, 2: great-grandchildren, etc."""
        if depth < 1:
            return {'error': 'Depth must be at least 1'}
        hops = int(depth) + 1
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            found = self._ids(session, f"""
                MATCH (:Person {{id: $id}})-[:PARENT_OF*{hops}]->(d:Person)
                RETURN DISTINCT d.id AS id""", id=person_id)
        return {'descendants': found, 'depth': depth}

    @staticmethod
    def _filter_gender(session, ids: List[str], relationship: int) -> List[str]:
        """relationship 0 = everyone, 1 = males only, 2 = females only"""
        if relationship not in (1, 2) or not ids:
            return ids
        want = ('male', 'm') if relationship == 1 else ('female', 'f')
        return [r['id'] for r in session.run(
            "UNWIND $ids AS id MATCH (p:Person {id: id}) RETURN p.id AS id, toLower(coalesce(p.gender, '')) AS g",
            ids=ids) if r['g'] in want]

    def _parents_siblings(self, session, person_id: str) -> Dict[str, List[str]]:
        parents = self._ids(session, "MATCH (par:Person)-[:PARENT_OF]->(:Person {id: $id}) RETURN par.id AS id",
                            id=person_id)
        full, half = [], []
        for par in parents:
            g = self._sibling_groups(session, par)
            full += g['full']
            half += g['half']
        full = list(dict.fromkeys(x for x in full if x not in parents))
        half = list(dict.fromkeys(x for x in half if x not in parents and x not in full))
        return {'full': full, 'half': half}

    def uncle_aunt(self, person_id: str, relationship: int = 0) -> Dict:
        """
        Uncles/aunts: full and half siblings of the person's parents.
        byMarriage lists their spouses (uncles/aunts by marriage).

        Args:
            person_id: ID of the person
            relationship: Filter by gender (0=all, 1=uncles only, 2=aunts only)
        """
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            g = self._parents_siblings(session, person_id)
            blood = g['full'] + g['half']
            by_marriage = self._ids(session, """
                UNWIND $ids AS id MATCH (:Person {id: id})-[:SPOUSE_OF]-(sp:Person)
                WHERE NOT sp.id IN $ids AND NOT (sp)-[:PARENT_OF]->(:Person {id: $me})
                RETURN DISTINCT sp.id AS id""", ids=blood, me=person_id)
            return {
                'uncles': self._filter_gender(session, blood, relationship),
                'halfUncles': self._filter_gender(session, g['half'], relationship),
                'byMarriage': self._filter_gender(session, by_marriage, relationship),
            }

    def return_cousins(self, person_id: str) -> Dict:
        """First cousins: children of the person's uncles and aunts (full or half)"""
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            g = self._parents_siblings(session, person_id)
            cousins = self._ids(session, """
                UNWIND $ids AS id MATCH (:Person {id: id})-[:PARENT_OF]->(c:Person)
                WHERE c.id <> $me
                RETURN DISTINCT c.id AS id""", ids=g['full'] + g['half'], me=person_id)
        return {'cousins': cousins}

    def return_nieces_nephews(self, person_id: str, relationship: int = 0) -> Dict:
        """Children of the person's full and half siblings (1 = nephews only, 2 = nieces only)"""
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            g = self._sibling_groups(session, person_id)
            kids = self._ids(session, """
                UNWIND $ids AS id MATCH (:Person {id: id})-[:PARENT_OF]->(c:Person)
                RETURN DISTINCT c.id AS id""", ids=g['full'] + g['half'])
            return {'niecesNephews': self._filter_gender(session, kids, relationship)}

    def step_parent(self, person_id: str) -> Dict:
        """Step-parents: spouses (current or previous) of a parent who are not themselves a parent"""
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            return {'stepParents': self._ids(session, """
                MATCH (p:Person {id: $id})<-[:PARENT_OF]-(:Person)-[:SPOUSE_OF]-(sp:Person)
                WHERE NOT (sp)-[:PARENT_OF]->(p)
                RETURN DISTINCT sp.id AS id""", id=person_id)}

    def step_children(self, person_id: str) -> Dict:
        """Step-children: children of a spouse (current or previous) who are not this person's children"""
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            return {'stepChildren': self._ids(session, """
                MATCH (p:Person {id: $id})-[:SPOUSE_OF]-(:Person)-[:PARENT_OF]->(c:Person)
                WHERE c <> p AND NOT (p)-[:PARENT_OF]->(c)
                RETURN DISTINCT c.id AS id""", id=person_id)}

    def return_spouses(self, person_id: str) -> Dict:
        """All spouses with their status (current or previous)"""
        with self.driver.session(database=self.database) as session:
            if not self._exists(session, person_id):
                return {'error': 'Person not found'}
            return {'spouses': [{'id': r['id'], 'status': r['status'] or 'current'} for r in session.run(
                "MATCH (:Person {id: $id})-[s:SPOUSE_OF]-(sp:Person) RETURN sp.id AS id, s.status AS status",
                id=person_id)]}

    # Invitation operations
    def create_invitation(self, invitation) -> Optional['Invitation']:
        """Create a new invitation in the database"""
        from models.invitation import Invitation

        with self.driver.session(database=self.database) as session:
            query = """
            CREATE (i:Invitation {
                id: $id,
                token: $token,
                inviterUserId: $inviterUserId,
                targetPersonId: $targetPersonId,
                recipientEmail: $recipientEmail,
                status: $status,
                createdAt: $createdAt,
                expiresAt: $expiresAt,
                acceptedAt: $acceptedAt
            })
            RETURN i
            """

            result = session.run(
                query,
                id=invitation.id,
                token=invitation.token,
                inviterUserId=invitation.inviter_user_id,
                targetPersonId=invitation.target_person_id,
                recipientEmail=invitation.recipient_email,
                status=invitation.status,
                createdAt=invitation.created_at,
                expiresAt=invitation.expires_at,
                acceptedAt=invitation.accepted_at
            )

            record = result.single()
            if record:
                return invitation
            return None

    def get_invitation_by_token(self, token: str) -> Optional['Invitation']:
        """Get an invitation by its token"""
        from models.invitation import Invitation

        with self.driver.session(database=self.database) as session:
            query = "MATCH (i:Invitation {token: $token}) RETURN i"
            result = session.run(query, token=token)
            record = result.single()

            if record:
                node = record['i']
                return Invitation(
                    id=node['id'],
                    token=node['token'],
                    inviter_user_id=node['inviterUserId'],
                    target_person_id=node['targetPersonId'],
                    recipient_email=node['recipientEmail'],
                    status=node['status'],
                    created_at=node['createdAt'],
                    expires_at=node['expiresAt'],
                    accepted_at=node.get('acceptedAt')
                )
            return None

    def update_invitation(self, invitation_id: str, updates: dict) -> bool:
        """Update an invitation"""
        with self.driver.session(database=self.database) as session:
            # Build SET clause dynamically
            set_clauses = []
            params = {'id': invitation_id}

            for key, value in updates.items():
                set_clauses.append(f"i.{key} = ${key}")
                params[key] = value

            if not set_clauses:
                return False

            query = f"""
            MATCH (i:Invitation {{id: $id}})
            SET {', '.join(set_clauses)}
            RETURN i
            """

            result = session.run(query, **params)
            return result.single() is not None

    # Hidden Relationship operations (soft delete)
    def hide_relationship(self, user_id: str, person_id: str, hidden_person_id: str,
                         relationship_type: str, parent_slot: Optional[int] = None) -> dict:
        """
        Hide a relationship for a specific user (soft delete)

        Args:
            user_id: User hiding the relationship
            person_id: User's person node
            hidden_person_id: The related person to hide
            relationship_type: 'parent' or 'child'
            parent_slot: 1 or 2 for parent relationships
        """
        with self.driver.session(database=self.database) as session:
            # Verify user owns person_id
            person = self.get_person(person_id)
            if not person or person.claimed_by != user_id:
                return {'error': 'Not authorized'}

            # Check if already hidden
            check_query = """
            MATCH (h:HiddenRelationship {
                userId: $userId,
                personId: $personId,
                hiddenPersonId: $hiddenPersonId,
                relationshipType: $relationshipType
            })
            RETURN h
            """
            existing = session.run(
                check_query,
                userId=user_id,
                personId=person_id,
                hiddenPersonId=hidden_person_id,
                relationshipType=relationship_type
            )
            if existing.single():
                return {'error': 'Relationship already hidden'}

            # Create HiddenRelationship node
            hidden_id = str(uuid.uuid4())
            query = """
            CREATE (h:HiddenRelationship {
                id: $id,
                userId: $userId,
                personId: $personId,
                hiddenPersonId: $hiddenPersonId,
                relationshipType: $relationshipType,
                parentSlot: $parentSlot,
                createdAt: $createdAt
            })
            RETURN h
            """
            session.run(
                query,
                id=hidden_id,
                userId=user_id,
                personId=person_id,
                hiddenPersonId=hidden_person_id,
                relationshipType=relationship_type,
                parentSlot=parent_slot,
                createdAt=datetime.utcnow().isoformat()
            )
            return {'success': True, 'hiddenRelationshipId': hidden_id}

    def get_hidden_relationships(self, user_id: str) -> List[Dict]:
        """Get all relationships hidden by user"""
        with self.driver.session(database=self.database) as session:
            query = """
            MATCH (h:HiddenRelationship {userId: $userId})
            RETURN h
            """
            result = session.run(query, userId=user_id)
            return [dict(record['h']) for record in result]

    def unhide_relationship(self, user_id: str, hidden_relationship_id: str) -> dict:
        """Remove hidden relationship (restore visibility)"""
        with self.driver.session(database=self.database) as session:
            query = """
            MATCH (h:HiddenRelationship {id: $hiddenId, userId: $userId})
            DELETE h
            RETURN COUNT(h) as deleted
            """
            result = session.run(query, hiddenId=hidden_relationship_id, userId=user_id)
            record = result.single()
            if record and record['deleted'] > 0:
                return {'success': True}
            return {'error': 'Hidden relationship not found'}
