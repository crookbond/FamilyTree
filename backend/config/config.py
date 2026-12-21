import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Application configuration"""

    # Flask config
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    DEBUG = os.getenv('FLASK_DEBUG', 'True') == 'True'

    # Neo4j config
    NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
    NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
    NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', 'password')

    # Environments: 'prod' (default) is the real family tree; 'test' is a separate database
    # for seed data and test scripts. Set APP_ENV=test (or run `python app.py --test`).
    APP_ENV = os.getenv('APP_ENV', 'prod').strip().lower()
    IS_TEST = APP_ENV == 'test'
    PROD_DATABASE = os.getenv('NEO4J_DATABASE', 'familytree')
    TEST_DATABASE = os.getenv('NEO4J_TEST_DATABASE', 'familytree-test')
    NEO4J_DATABASE = TEST_DATABASE if IS_TEST else PROD_DATABASE

    # Backend port: prod 5000, test 5001 (so both can run side by side)
    PORT = int(os.getenv('TEST_PORT', '5001')) if IS_TEST else int(os.getenv('PORT', '5000'))
    API_URL = os.getenv('API_URL', f'http://127.0.0.1:{PORT}/api')

    # Email config (for verification and invitations)
    SMTP_HOST = None if IS_TEST else os.getenv('SMTP_HOST', None)  # tests never send real email
    SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
    SMTP_USER = os.getenv('SMTP_USER', None)
    SMTP_PASSWORD = os.getenv('SMTP_PASSWORD', None)
    FROM_EMAIL = os.getenv('FROM_EMAIL', 'noreply@familytree.app')

    # Frontend URL (for verification and invitation links)
    FRONTEND_URL = os.getenv('FRONTEND_URL', 'http://localhost:5173')

    # Sign-in is Google only; no passwords are stored. Email + password sign-in and register
    # exist only for the TEST database's seeded accounts (PASSWORD_LOGIN=1 forces it on).
    PASSWORD_LOGIN = os.getenv('PASSWORD_LOGIN', '1' if IS_TEST else '0').strip() in ('1', 'true', 'yes')

    # Email verification
    EMAIL_VERIFICATION_REQUIRED = os.getenv('EMAIL_VERIFICATION_REQUIRED', 'False') == 'True'
    EMAIL_VERIFICATION_EXPIRY_HOURS = int(os.getenv('EMAIL_VERIFICATION_EXPIRY_HOURS', '24'))

    @classmethod
    def describe(cls) -> str:
        return f"{cls.APP_ENV.upper()} environment, database '{cls.NEO4J_DATABASE}', port {cls.PORT}"


if Config.IS_TEST and Config.TEST_DATABASE == Config.PROD_DATABASE:
    raise RuntimeError('NEO4J_TEST_DATABASE must differ from NEO4J_DATABASE')
