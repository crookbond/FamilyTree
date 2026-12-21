"""
Shared helpers for the people tests (test_people_add / _query / _remove).

Every test run gets a unique tag used as the last name of everything it creates, so a run
only ever touches its own data, and cleanup() removes it all even when a check fails.
Needs the test backend: python app.py --test
"""
import testenv  # noqa: F401  must stay first: runs against the TEST database

import json
import sys
import urllib.error
import urllib.request
import uuid

from neo4j import GraphDatabase


class PeopleTest:
    def __init__(self, name: str):
        self.name = name
        self.tag = 'zzt' + uuid.uuid4().hex[:8]
        self.results = []
        self.driver = GraphDatabase.driver(testenv.NEO4J_URI, auth=(testenv.NEO4J_USER, testenv.NEO4J_PASSWORD))
        self._require_backend()
        print(f'\n=== {name} (tag {self.tag}) ===')

    # ---- plumbing -------------------------------------------------------
    def _require_backend(self):
        try:
            status, body = self.call('GET', '/health')
        except Exception:
            status, body = None, None
        if status != 200 or (body or {}).get('environment') != 'test':
            sys.exit(f'Test backend not reachable at {testenv.API_URL} (or not in test mode). '
                     'Start it with: python app.py --test')

    def call(self, method: str, path: str, user: str = None, body: dict = None, raw_body: bytes = None):
        """Call the API as `user` (a user id, sent the way the frontend sends it). Returns (status, json)."""
        url = testenv.API_URL + path
        if user and method in ('GET', 'DELETE'):
            url += ('&' if '?' in url else '?') + 'userId=' + user
        data = raw_body
        if data is None and method in ('POST', 'PUT', 'PATCH'):
            data = json.dumps({**(body or {}), **({'userId': user} if user else {})}).encode()
        headers = {'Content-Type': 'application/json', **testenv.auth_header(user)}
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b'null')
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw or b'null')
            except ValueError:
                return e.code, {'raw': raw[:200].decode(errors='replace')}

    def call_raw(self, method: str, path: str, headers: dict = None, body: dict = None):
        """Call the API with exactly these headers and body (no automatic sign-in)."""
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(testenv.API_URL + path, data=data, method=method,
                                     headers={'Content-Type': 'application/json', **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b'null')
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw or b'null')
            except ValueError:
                return e.code, {'raw': raw[:200].decode(errors='replace')}

    def db(self, query: str, **params):
        with self.driver.session(database=testenv.DATABASE) as s:
            return s.run(query, **params).data()

    # ---- fixtures -------------------------------------------------------
    def make_user(self, first: str) -> str:
        """A test login (created directly; the tests are about people, not registration)."""
        uid = str(uuid.uuid4())
        self.db("CREATE (:User {id: $id, email: $email, firstName: $first, lastName: $tag, "
                "birthday: '', emailVerified: true})",
                id=uid, email=f'{first.lower()}.{self.tag}@example.test', first=first, tag=self.tag)
        return uid

    def make_person(self, user: str, first: str, **fields) -> dict:
        status, body = self.call('POST', '/persons', user, {'firstName': first, 'lastName': self.tag, **fields})
        assert status == 201, f'could not create {first}: {status} {body}'
        return body

    def claim(self, person_id: str, user: str):
        self.db("MATCH (p:Person {id: $p}) SET p.claimedBy = $u", p=person_id, u=user)

    def get(self, person_id: str, user: str):
        return self.call('GET', f'/persons/{person_id}', user)

    # ---- checks ---------------------------------------------------------
    def check(self, name: str, condition, detail=''):
        ok = bool(condition)
        self.results.append((name, ok))
        print(('  PASS  ' if ok else '  FAIL  ') + name + ('' if ok else f'\n          got: {detail}'))
        return ok

    def finish(self):
        try:
            removed = self.db("MATCH (n) WHERE (n:Person OR n:User) AND n.lastName = $t "
                              "OPTIONAL MATCH (x)-[:EDIT_OF|DISPUTE_OF]->(n) "
                              "DETACH DELETE x, n RETURN count(DISTINCT n) AS n", t=self.tag)[0]['n']
            print(f'  cleanup: removed {removed} test nodes')
        finally:
            self.driver.close()
        passed = sum(ok for _, ok in self.results)
        print(f'\n{self.name}: {passed}/{len(self.results)} passed')
        sys.exit(0 if passed == len(self.results) else 1)
