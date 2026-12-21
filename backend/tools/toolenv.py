"""
Shared setup for scripts in tools/. Import it first:

    import toolenv  # must stay first

Tools work on the PRODUCTION database (your real family tree) by default.
Add --test to any tool, or set APP_ENV=test, to run it against the test database.
"""
import os
import sys

if '--test' in sys.argv:
    sys.argv.remove('--test')
    os.environ['APP_ENV'] = 'test'

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from config.config import Config  # noqa: E402

DATABASE = Config.NEO4J_DATABASE
IS_TEST = Config.IS_TEST
NEO4J_URI = Config.NEO4J_URI.replace('//localhost', '//127.0.0.1')  # localhost costs ~2s per connection here
NEO4J_USER = Config.NEO4J_USER
NEO4J_PASSWORD = Config.NEO4J_PASSWORD

print(f'[{os.path.basename(sys.argv[0])}] {Config.describe()}', file=sys.stderr)


def confirm_production(action: str):
    """Make destructive tools ask before touching the real family tree."""
    if IS_TEST:
        return
    print(f"\nThis will {action} in the PRODUCTION database '{DATABASE}' (your real family tree).")
    answer = input(f"Type the database name ({DATABASE}) to continue, anything else to stop: ").strip()
    if answer != DATABASE:
        sys.exit('Stopped. Nothing was changed.')
