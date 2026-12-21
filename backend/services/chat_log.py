"""
Each person's conversation with the family assistant, kept so they can see what they asked and
what was changed. Stored as (:User)-[:SAID]->(:AssistantMessage) nodes, visible only to that user.
"""
import json
import time
import uuid
from typing import List, Optional

KEEP = 500          # messages kept per person; older ones are dropped
_ready = set()


class ChatLog:
    def __init__(self, service):
        self.service = service

    def _session(self):
        db = self.service.database
        if db not in _ready:
            with self.service.driver.session(database=db) as s:
                s.run("CREATE INDEX assistant_message_user IF NOT EXISTS "
                      "FOR (m:AssistantMessage) ON (m.userId, m.at)").consume()
            _ready.add(db)
        return self.service.driver.session(database=db)

    def add(self, user_id: str, role: str, text: str, results: Optional[list] = None,
            pending_id: Optional[str] = None, preview: Optional[dict] = None, changed: bool = False) -> dict:
        msg = {'id': str(uuid.uuid4()), 'userId': user_id, 'role': role, 'text': text or '',
               'at': time.time(), 'changed': bool(changed), 'pendingId': pending_id,
               'results': json.dumps(results or []), 'preview': json.dumps(preview) if preview else None}
        with self._session() as s:
            s.run("""MATCH (u:User {id: $u}) CREATE (u)-[:SAID]->(m:AssistantMessage) SET m = $m""",
                  u=user_id, m={k: v for k, v in msg.items() if v is not None}).consume()
            s.run("""MATCH (m:AssistantMessage {userId: $u}) WITH m ORDER BY m.at DESC SKIP $keep
                     DETACH DELETE m""", u=user_id, keep=KEEP).consume()
        return msg

    def recent(self, user_id: str, limit: int = 200) -> List[dict]:
        with self._session() as s:
            rows = s.run("""MATCH (m:AssistantMessage {userId: $u}) WITH m ORDER BY m.at DESC LIMIT $n
                            RETURN m ORDER BY m.at""", u=user_id, n=limit).data()
        out = []
        for r in rows:
            m = dict(r['m'])
            out.append({'id': m['id'], 'role': m['role'], 'text': m.get('text', ''), 'at': m['at'],
                        'changed': m.get('changed', False), 'pendingId': m.get('pendingId'),
                        'results': json.loads(m.get('results') or '[]'),
                        'preview': json.loads(m['preview']) if m.get('preview') else None})
        return out

    def clear(self, user_id: str) -> int:
        with self._session() as s:
            return s.run("MATCH (m:AssistantMessage {userId: $u}) DETACH DELETE m RETURN count(*) AS n",
                         u=user_id).single()['n']
