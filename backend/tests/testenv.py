"""
Import this first in every test, seed and utility script in tests/:

    import testenv  # must stay first

It switches the process to the TEST environment (database 'familytree-test', backend on
port 5001) before anything reads the configuration, and stops the script if it would
reach the real family tree. Scripts that call the API need the test backend running:

    python app.py --test
"""
import os
import sys

os.environ['APP_ENV'] = 'test'

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config.config import Config  # noqa: E402

if 'config.config' in sys.modules and not Config.IS_TEST:
    sys.exit('testenv: configuration was loaded before testenv, so it points at production. '
             'Put `import testenv` at the very top of the script.')
if Config.NEO4J_DATABASE == Config.PROD_DATABASE:
    sys.exit(f"testenv: refusing to run - database '{Config.NEO4J_DATABASE}' is the production database.")

DATABASE = Config.NEO4J_DATABASE
API_URL = Config.API_URL                      # e.g. http://127.0.0.1:5001/api
SERVER_URL = API_URL.rsplit('/api', 1)[0]     # e.g. http://127.0.0.1:5001
NEO4J_URI = Config.NEO4J_URI.replace('//localhost', '//127.0.0.1')  # localhost costs ~2s per connection here
NEO4J_USER = Config.NEO4J_USER
NEO4J_PASSWORD = Config.NEO4J_PASSWORD

print(f'[testenv] {Config.describe()}')


# ---- Sign-in for test scripts ------------------------------------------------
# The API trusts only signed tokens (Authorization: Bearer ...). Tests create users directly
# in the test database, so they mint tokens here with the same secret the backend uses.
from api.auth_middleware import issue_token  # noqa: E402


def token_for(user_id: str) -> str:
    return issue_token(user_id)


def auth_header(user_id: str) -> dict:
    return {'Authorization': f'Bearer {issue_token(user_id)}'} if user_id else {}


def seed_user_id() -> str:
    """A fixed 'Seed Runner' account in the test database, for seed scripts that add people."""
    from neo4j import GraphDatabase
    drv = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    with drv.session(database=DATABASE) as s:
        s.run("MERGE (u:User {id: 'seed-runner'}) ON CREATE SET u.email = 'seed-runner@example.test', "
              "u.firstName = 'Seed', u.lastName = 'Runner', u.birthday = '', u.emailVerified = true").consume()
    drv.close()
    return 'seed-runner'


# Older scripts use `requests` and pass a userId the old way (query string or JSON body).
# In this test process only, turn that userId into a signed token so they keep working.
try:
    import requests as _requests

    _original_request = _requests.Session.request

    def _request_with_token(self, method, url, **kwargs):
        headers = dict(kwargs.get('headers') or {})
        if 'Authorization' not in headers:
            params, body = kwargs.get('params'), kwargs.get('json')
            uid = (params or {}).get('userId') if isinstance(params, dict) else None
            uid = uid or ((body or {}).get('userId') if isinstance(body, dict) else None)
            if uid:
                headers.update(auth_header(uid))
                kwargs['headers'] = headers
        return _original_request(self, method, url, **kwargs)

    _requests.Session.request = _request_with_token
except ImportError:
    pass
