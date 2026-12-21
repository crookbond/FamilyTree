"""
services/llm.py against a stand-in OpenAI-compatible server (no key, no network, no backend):
the request it sends, falling back when a model rejects the JSON-schema option, ```json fences,
refusals, and errors that make the assistant use its rules for a while.

    python tests/test_llm_providers.py
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from services import llm  # noqa: E402

seen, mode = [], {'v': 'ok'}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        seen.append({'path': self.path, 'auth': self.headers.get('Authorization'), 'body': body})
        fmt = (body.get('response_format') or {}).get('type')
        m = mode['v']
        if m == 'bad-key':
            return self._send(401, {'error': 'bad key'})
        if m == 'busy':
            return self._send(429, {'error': 'slow down'})
        if m == 'no-schema' and fmt == 'json_schema':
            return self._send(400, {'error': 'response_format json_schema not supported'})
        if m == 'refuse':
            return self._send(200, {'choices': [{'message': {'content': None, 'refusal': 'no'}, 'finish_reason': 'stop'}]})
        content = '{"answer": 42}' if m != 'fenced' else '```json\n{"answer": 42}\n```'
        self._send(200, {'choices': [{'message': {'content': content}, 'finish_reason': 'stop'}]})

    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


server = HTTPServer(('127.0.0.1', 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
for k in ('LLM_API_KEY', 'OPENROUTER_API_KEY', 'OPENAI_API_KEY', 'LLM_MODEL', 'ASSISTANT_MODEL'):
    os.environ.pop(k, None)
os.environ.update(LLM_PROVIDER='compatible', LLM_BASE_URL=f'http://127.0.0.1:{server.server_port}/v1',
                  LLM_API_KEY='test-key', LLM_MODEL='some-model')
llm._providers.clear()

passed, failed = 0, []


def check(name, ok, detail=''):
    global passed
    if ok:
        passed += 1
        print('  PASS ', name)
    else:
        failed.append(name)
        print('  FAIL ', name, detail)


SCHEMA = {'type': 'object', 'properties': {'answer': {'type': 'integer'}}, 'required': ['answer']}

check('ready with a base URL, key and model', llm.ready())
r = llm.complete('system text', 'user text', schema=SCHEMA)
req = seen[-1]
check('answer comes back', json.loads(r.text) == {'answer': 42} and not r.refused, r)
check('posts to /chat/completions with the key', req['path'] == '/v1/chat/completions' and req['auth'] == 'Bearer test-key', req)
check('sends the model, system and user messages', req['body']['model'] == 'some-model' and
      [m['role'] for m in req['body']['messages']] == ['system', 'user'], req['body'])
check('asks for the JSON schema first', req['body']['response_format']['type'] == 'json_schema', req['body'])

mode['v'] = 'no-schema'
seen.clear()
r = llm.complete('system text', 'user text', schema=SCHEMA)
check('a model without schema support gets plain JSON, with the schema in the prompt',
      len(seen) == 2 and seen[1]['body']['response_format']['type'] == 'json_object'
      and '"answer"' in seen[1]['body']['messages'][0]['content'] and json.loads(r.text) == {'answer': 42},
      [s['body'].get('response_format') for s in seen])

mode['v'] = 'fenced'
check('```json fences are removed', json.loads(llm.complete('s', 'u', schema=SCHEMA).text) == {'answer': 42})

mode['v'] = 'ok'
r = llm.complete('s', 'u')
check('without a schema, no response format is sent', 'response_format' not in seen[-1]['body'], seen[-1]['body'])

mode['v'] = 'refuse'
check('a refusal is reported as refused', llm.complete('s', 'u', schema=SCHEMA).refused)

for m, wait in (('bad-key', 3600), ('busy', 60)):
    mode['v'] = m
    try:
        llm.complete('s', 'u')
        check(f'{m}: raises Unavailable', False, 'no error')
    except llm.Unavailable as e:
        check(f'{m}: raises Unavailable, retry in {wait}s', e.retry_in == wait, e.retry_in)

# The assistant uses its rules for a while after a failure, then tries the model again
from services import assistant  # noqa: E402
mode['v'] = 'bad-key'
p = assistant.AIParser()
check('assistant: no answer while the key is refused', p.parse('who is my father', []) is None)
check('assistant: then waits before asking again', not p.available() and 'HTTP 401' in (p.last_error or ''), p.last_error)

os.environ['LLM_PROVIDER'] = 'nonsense'
check('an unknown provider is simply not ready', not llm.ready())
os.environ['LLM_PROVIDER'] = 'openrouter'
os.environ.pop('LLM_BASE_URL')
check('openrouter has its address built in', llm._current().base_url() == 'https://openrouter.ai/api/v1')
os.environ['LLM_PROVIDER'] = 'ollama'
os.environ.pop('LLM_API_KEY')
check('ollama (local) needs no key', llm.ready())
os.environ.pop('LLM_PROVIDER')
check('Anthropic stays the default', llm.provider() == 'anthropic' and llm.model() == 'some-model')

server.shutdown()
print(f'\nLLM providers: {passed}/{passed + len(failed)} passed')
sys.exit(1 if failed else 0)
