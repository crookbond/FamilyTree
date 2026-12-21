"""
Run FamilyTree for real: the API and the built web app on one port, with waitress
(a production web server that works on Windows) instead of Flask's development server.

    cd frontend && npm run build          # once, and after each update
    cd backend  && venv\\Scripts\\python serve.py

Options (or the same names in backend/.env):
    --port 8080        SERVE_PORT    the port to listen on (default 8080)
    --lan              SERVE_HOST=0.0.0.0   also accept other devices on your network.
                       Leave it off when a tunnel (Cloudflare, Tailscale) brings people in:
                       the tunnel connects from this machine, so nothing else needs the port.
    --test                           the test database instead of your real family tree

Always uses the prod database unless --test is given.
"""
import argparse
import logging
import os
import socket
import sys
import time

parser = argparse.ArgumentParser(description='Serve FamilyTree (API + web app) with waitress')
parser.add_argument('--port', type=int, default=int(os.getenv('SERVE_PORT', '8080')))
parser.add_argument('--lan', action='store_true', help='listen on all network interfaces')
parser.add_argument('--test', action='store_true', help='use the test database')
args = parser.parse_args()
if args.test:
    os.environ['APP_ENV'] = 'test'

from waitress import serve  # noqa: E402

from app import create_app  # noqa: E402
from api import frontend  # noqa: E402
from config.config import Config  # noqa: E402

logging.basicConfig(level=logging.WARNING, format='%(asctime)s %(levelname)s %(name)s: %(message)s', force=True)
log = logging.getLogger('serve')
log.setLevel(logging.INFO)


def wait_for_database(timeout=120):
    host, port = '127.0.0.1', 7687
    uri = Config.NEO4J_URI.split('://', 1)[-1]
    if ':' in uri:
        host, port = uri.rsplit(':', 1)[0], int(uri.rsplit(':', 1)[1].split('/')[0])
    host = '127.0.0.1' if host == 'localhost' else host
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=2):
                return True
        except OSError:
            time.sleep(2)
    return False


def main():
    host = '0.0.0.0' if args.lan or os.getenv('SERVE_HOST') == '0.0.0.0' else '127.0.0.1'
    if not wait_for_database():
        log.error('Neo4j is not answering at %s; start the database first', Config.NEO4J_URI)
        sys.exit(1)
    if not frontend.built():
        log.warning('No built web app in %s: run `npm run build` in frontend/. Serving the API only.',
                    frontend.DIST)
    app = create_app()
    log.info('FamilyTree (%s database: %s) on http://%s:%d', Config.APP_ENV, Config.NEO4J_DATABASE,
             'localhost' if host == '127.0.0.1' else host, args.port)
    serve(app, host=host, port=args.port, threads=8, ident='FamilyTree',
          url_scheme='https' if os.getenv('BEHIND_HTTPS') == '1' else 'http')


if __name__ == '__main__':
    main()
