import os
import sys

# `python app.py --test` runs against the test database (must be set before config loads)
if '--test' in sys.argv:
    os.environ['APP_ENV'] = 'test'

from flask import Flask, request
from flask_cors import CORS
from config.config import Config
from api.routes import register_routes
import logging
import time
import socket
import subprocess
import sys

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

SECRET_HEADERS = {'authorization', 'cookie', 'x-api-key'}
SECRET_FIELDS = {'password', 'credential', 'token', 'currentpassword', 'newpassword', 'code', 'idtoken'}


def redact_headers(headers):
    return {k: ('[hidden]' if k.lower() in SECRET_HEADERS else v) for k, v in headers.items()}


def redact_body(body):
    if isinstance(body, dict):
        return {k: ('[hidden]' if k.lower() in SECRET_FIELDS else redact_body(v)) for k, v in body.items()}
    if isinstance(body, list):
        return [redact_body(v) for v in body]
    return body


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Enable CORS for frontend
    CORS(app)

    # Request logging middleware
    @app.before_request
    def log_request_info():
        logger.info('=== Incoming Request ===')
        logger.info(f'Method: {request.method}')
        logger.info(f'Path: {request.path}')
        # never log sign-in tokens, passwords or Google credentials
        logger.info(f'Headers: {redact_headers(request.headers)}')
        body = request.get_json(silent=True)
        if body:
            logger.info(f'Body: {redact_body(body)}')
        request.start_time = time.time()

    @app.after_request
    def log_response_info(response):
        duration = time.time() - request.start_time
        logger.info('=== Outgoing Response ===')
        logger.info(f'Status: {response.status}')
        logger.info(f'Duration: {duration:.3f}s')

        # Special logging for privacy changes
        if 'toggle-privacy' in request.path and response.status_code == 200:
            try:
                response_data = response.get_json()
                if response_data and 'person' in response_data:
                    person = response_data['person']
                    logger.info(f'PRIVACY CHANGE: Person {person.get("id")} ({person.get("firstName")} {person.get("lastName")}) - Privacy: {"ENABLED" if person.get("isPrivate") else "DISABLED"}')
            except:
                pass

        logger.info('========================')
        return response

    # Register API routes
    register_routes(app)
    from api.frontend import register_frontend
    register_frontend(app)  # the built web app, if there is one (after the API routes)

    logger.info('Flask application initialized successfully')
    return app

def check_neo4j_running():
    """Check if Neo4j is running on port 7687"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        result = sock.connect_ex(('localhost', 7687))
        sock.close()
        return result == 0
    except:
        return False

def wait_for_neo4j():
    """Wait for Neo4j to become available"""
    logger.info("Waiting for Neo4j to be ready...")
    max_wait = 60
    waited = 0

    while not check_neo4j_running() and waited < max_wait:
        time.sleep(2)
        waited += 2
        if waited % 10 == 0:
            logger.info(f"  Still waiting... ({waited} seconds)")

    return check_neo4j_running()

if __name__ == '__main__':
    logger.info('Starting Family Tree Backend Server...')

    # Check if Neo4j is running
    if not check_neo4j_running():
        logger.warning("Neo4j is not running on port 7687")
        logger.warning("\n" + "="*70)
        logger.warning("PLEASE START NEO4J")
        logger.warning("="*70)
        logger.warning("\nOpen Neo4j Desktop and start your database, then:")
        logger.warning("  - The backend will wait up to 60 seconds for Neo4j")
        logger.warning("  - Or press Ctrl+C to cancel and start Neo4j first")
        logger.warning("\n" + "="*70 + "\n")

        if not wait_for_neo4j():
            logger.error("\n" + "="*70)
            logger.error("NEO4J NOT DETECTED")
            logger.error("="*70)
            logger.error("\nNeo4j did not start within 60 seconds.")
            logger.error("\nTo start Neo4j:")
            logger.error("  1. Open Neo4j Desktop application")
            logger.error("  2. Click the 'Start' button on your database")
            logger.error("  3. Wait for status to show 'Active'")
            logger.error("  4. Then run this backend server again")
            logger.error("\n" + "="*70)
            sys.exit(1)
        else:
            logger.info("✓ Neo4j is now running!")
    else:
        logger.info("✓ Neo4j is running on port 7687")

    app = create_app()
    logger.info("Starting backend: %s", Config.describe())
    app.run(debug=True, host='0.0.0.0', port=Config.PORT)
