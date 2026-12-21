"""
Who may see whom.

A signed-in user sees only their own family: everyone joined, by any chain of family links
(parent, spouse, proposed or disputed), to the profile they claimed or to a person they added
themselves. People in other families stay invisible to them, as if they did not exist (404).
The site admin (ADMIN_USER_IDS) sees everyone.

The family links are loaded once per change (services/cache.py) and split into families with
union-find, so a check costs a set lookup.
"""
from typing import Dict, Iterable, Optional, Set

from services import cache
from services.neo4j_service import ALL_LINK_TYPES
from services.stewardship import admin_ids


def _families(service) -> Dict[str, str]:
    """person id -> the id that names their family."""
    def build():
        parent: Dict[str, str] = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        with service.driver.session(database=service.database) as s:
            for rec in s.run("MATCH (p:Person) RETURN p.id AS id"):
                find(rec['id'])
            for rec in s.run(f"MATCH (a:Person)-[:{ALL_LINK_TYPES}]->(b:Person) RETURN a.id AS a, b.id AS b"):
                ra, rb = find(rec['a']), find(rec['b'])
                if ra != rb:
                    parent[ra] = rb
        return {x: find(x) for x in list(parent)}
    return cache.get_or_build(('families', service.database), build)


def visible_ids(service, user_id: Optional[str]) -> Optional[Set[str]]:
    """The ids this user may see; None means everyone (the admin)."""
    if not user_id:
        return set()
    if user_id in admin_ids():
        return None

    def build():
        with service.driver.session(database=service.database) as s:
            roots = [r['id'] for r in s.run(
                "MATCH (p:Person) WHERE p.claimedBy = $u OR p.createdBy = $u RETURN p.id AS id", u=user_id)]
        fam = _families(service)
        mine = {fam[r] for r in roots if r in fam}
        return {pid for pid, f in fam.items() if f in mine}
    return cache.get_or_build(('visible', service.database, user_id), build)


def can_see(service, user_id: Optional[str], person_ids: Iterable[Optional[str]]) -> bool:
    seen = visible_ids(service, user_id)
    if seen is None:
        return True
    return all(pid in seen for pid in person_ids if pid)


def link_people(service, link_id: str):
    with service.driver.session(database=service.database) as s:
        rec = s.run(f"MATCH (a:Person)-[r:{ALL_LINK_TYPES} {{id: $id}}]->(b:Person) RETURN a.id AS a, b.id AS b",
                    id=link_id).single()
    return (rec['a'], rec['b']) if rec else None


def only_visible(service, user_id: Optional[str], items, key=lambda x: x.get('id')):
    """Keep the items (dicts or objects, via key) whose person this user may see."""
    seen = visible_ids(service, user_id)
    if seen is None:
        return list(items)
    return [x for x in items if key(x) in seen]
