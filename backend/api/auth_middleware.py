"""
Sign-in for API requests.

After logging in (email + password today; Google or phone later) the client receives a
signed token and sends it on every request as `Authorization: Bearer <token>`. The server
trusts only the token: a `userId` in the query string or body no longer identifies anyone.
For routes that still read `userId` from the body, it is overwritten with the signed-in
user's id, so old client code keeps working but cannot act as someone else.
"""
from functools import wraps

from flask import request, jsonify
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

from config.config import Config

TOKEN_MAX_AGE = 60 * 60 * 24 * 30  # 30 days

_service = None


def _get_service():
    """One shared database connection; creating a driver per request costs ~2s on Windows."""
    global _service
    if _service is None:
        from services.neo4j_service import Neo4jService
        _service = Neo4jService()
    return _service


def _serializer():
    return URLSafeTimedSerializer(Config.SECRET_KEY, salt='familytree-auth')


def issue_token(user_id: str) -> str:
    """A signed token proving the holder signed in as this user."""
    return _serializer().dumps({'uid': user_id})


def _token_user_id():
    """The user id in a valid Authorization header, None if absent; raises ValueError if bad."""
    header = request.headers.get('Authorization', '')
    if not header:
        return None
    scheme, _, token = header.partition(' ')
    if scheme.lower() != 'bearer' or not token:
        raise ValueError('Authorization header must be "Bearer <token>"')
    try:
        return _serializer().loads(token, max_age=TOKEN_MAX_AGE)['uid']
    except SignatureExpired:
        raise ValueError('Your sign-in has expired. Please log in again.')
    except (BadSignature, KeyError, TypeError):
        raise ValueError('Invalid sign-in token')


def _bind_user(user):
    """Make the signed-in user the only identity the route can see."""
    request.current_user = user
    body = request.get_json(silent=True) if request.is_json else None
    if isinstance(body, dict):  # get_json caches this dict, so the route sees the change
        if user:
            body['userId'] = user.id
        else:
            body.pop('userId', None)


def require_auth(f):
    """The request must carry a valid sign-in token; request.current_user is that user."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            user_id = _token_user_id()
        except ValueError as e:
            return jsonify({'error': str(e)}), 401
        if not user_id:
            return jsonify({'error': 'Authentication required - please log in'}), 401
        user = _get_service().get_user_by_id(user_id)
        if not user:
            return jsonify({'error': 'Invalid user credentials'}), 401
        _bind_user(user)
        if person_guard and not person_guard(user.id, kwargs):
            return jsonify({'error': 'Person not found'}), 404
        return f(*args, **kwargs)

    return decorated_function


# Set by api/routes.py: may this user touch the people this request names? (services/visibility.py)
person_guard = None


def optional_auth(f):
    """Sign-in is optional; if a token is sent it must be valid. A bare userId is ignored."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            user_id = _token_user_id()
        except ValueError as e:
            return jsonify({'error': str(e)}), 401
        user = _get_service().get_user_by_id(user_id) if user_id else None
        if user_id and not user:
            return jsonify({'error': 'Invalid user credentials'}), 401
        _bind_user(user)
        return f(*args, **kwargs)

    return decorated_function
