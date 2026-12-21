from flask import Blueprint, request, jsonify, redirect, send_file
from services.neo4j_service import Neo4jService
from services.verification_service import VerificationService
from services.email_service import EmailService
from api.auth_middleware import require_auth, optional_auth, issue_token
from services import assistant as assistant_module
from services import cache
from services.photos import Photos, PhotoError
from services import google_auth, phone_auth, account_merge
from services.stewardship import Stewardship, CareError
from services import visibility
from api import auth_middleware
from config.config import Config
import hashlib
import time
import logging
import json as jsonlib

# a message to the family assistant may be many sentences: a paragraph about a whole branch
MAX_ASSISTANT_CHARS = 5000

# Create service instance
neo4j_service = Neo4jService()
family_assistant = assistant_module.Assistant(neo4j_service)
from services.chat_log import ChatLog  # noqa: E402
chat_log = ChatLog(neo4j_service)
from services.invites import Invites, InviteError  # noqa: E402
invites = Invites(neo4j_service)
from services.contact_match import ContactMatches, MatchError  # noqa: E402
contact_matches = ContactMatches(neo4j_service)
photos = Photos(neo4j_service, family_assistant.graph)
stewardship = Stewardship(neo4j_service)
photos.stewardship = stewardship  # a deceased profile's picture follows the same rule

# Request fields that name a person; each must be in the signed-in user's own family
PERSON_FIELDS = ('person_id', 'child_id', 'fromPersonId', 'toPersonId', 'keepId', 'duplicateId',
                 'personId', 'parentId', 'childId', 'spouseId', 'relatedPersonId', 'anchorId')


def _guard(user_id, view_args):
    ids = [view_args.get(k) for k in PERSON_FIELDS if view_args.get(k) != 'me']  # 'me' = your own profile
    body = request.get_json(silent=True) if request.is_json else None
    if isinstance(body, dict):
        ids += [body.get(k) for k in PERSON_FIELDS if isinstance(body.get(k), str)]
    for key in ('link_id', 'rel_id'):
        if view_args.get(key):
            ids += list(visibility.link_people(neo4j_service, view_args[key]) or ())
    return visibility.can_see(neo4j_service, user_id, ids)


auth_middleware.person_guard = _guard


def _actor():
    """The signed-in user's id, taken from their sign-in token (never from the request body)."""
    user = getattr(request, 'current_user', None)
    return user.id if user else None


def register_routes(app):
    """Register all API routes"""

    @app.before_request
    def reject_malformed_json():
        """A request body that claims to be JSON but isn't gets a clear 400, not a 500."""
        if request.method in ('POST', 'PUT', 'PATCH') and request.is_json and request.get_data():
            if request.get_json(silent=True) is None:
                return jsonify({'error': 'Request body is not valid JSON'}), 400

    # Reads that never change family data; every other successful write clears the cache
    READ_ONLY_POSTS = {'/api/assistant', '/api/auth/login', '/api/assistant/cancel'}
    # (ai-photo/generate also only makes a draft, but clearing the cache after it is harmless)

    @app.after_request
    def invalidate_cache_after_writes(response):
        if (request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and response.status_code < 400
                and request.path not in READ_ONLY_POSTS):
            cache.invalidate()
        return response

    # Open pages ask this every so often; when the answer changes, they redraw the family.
    # The start time keeps the number from repeating after a restart.
    started = format(int(time.time()), 'x')

    @app.route('/api/changes', methods=['GET'])
    @require_auth
    def changes():
        return jsonify({'version': f'{started}-{cache.version()}'}), 200

    @app.route('/api/persons/<person_id>/tree', methods=['GET'])
    @require_auth
    def get_tree(person_id):
        """
        The family tree around a person in one request ('me' = your own profile).
        ?up=2 generations of ancestors, ?down=all (or a number) of descendants.
        Cached until the next change; sends an ETag so an unchanged tree costs a 304.
        """
        me = request.current_user.id
        root = neo4j_service.find_person_claimed_by(me) if person_id == 'me' else person_id
        if not root:
            return jsonify({'error': 'You have not claimed a profile yet'}), 404
        try:
            up = int(request.args.get('up', 2))
            down_arg = request.args.get('down', 'all')
            down = 15 if down_arg == 'all' else int(down_arg)
            limit = int(request.args.get('limit', 1500))
        except ValueError:
            return jsonify({'error': 'up, down and limit must be numbers (or down=all)'}), 400
        wide = request.args.get('wide', '0') in ('1', 'true', 'yes')

        def build():
            tree = neo4j_service.get_tree(root, up, down, requesting_user_id=me, limit=limit, wide=wide)
            if tree is None:
                return None
            mine = photos.private_photos(me, [p['id'] for p in tree['people']])
            for p in tree['people']:
                if p['id'] in mine:
                    p.update(Photos.shown({}, mine[p['id']]))
            body = jsonlib.dumps(tree, separators=(',', ':')).encode()
            return body, '"' + hashlib.sha1(body).hexdigest()[:20] + '"'

        built = cache.get_or_build(('tree', root, up, down, limit, wide, me), build)
        if built is None:
            return jsonify({'error': 'Person not found'}), 404
        body, etag = built
        headers = {'ETag': etag, 'Cache-Control': 'private, no-cache', 'Content-Type': 'application/json'}
        if request.headers.get('If-None-Match') == etag:
            return '', 304, headers
        return body, 200, headers

    # ---- pictures and profile links (rules: services/photos.py) ----------------------------
    def _photo_call(fn, *args):
        try:
            return jsonify(fn(*args)), 200
        except PhotoError as e:
            return jsonify({'error': str(e)}), e.status

    @app.route('/api/photos/<name>', methods=['GET'])
    @app.route('/api/photos/drafts/<name>', methods=['GET'], endpoint='get_draft_photo')
    def get_photo(name):
        """Picture files. No sign-in (an <img> can't send one): the random name is the key."""
        path = photos.path_of(name, draft=request.path.startswith('/api/photos/drafts/'))
        if not path:
            return jsonify({'error': 'Not found'}), 404
        resp = send_file(path, mimetype='image/jpeg', max_age=31536000)
        resp.headers['Cache-Control'] = 'private, max-age=31536000, immutable'
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        return resp

    @app.route('/api/persons/<person_id>/pictures', methods=['GET'])
    @require_auth
    def get_pictures(person_id):
        return _photo_call(photos.view, _actor(), person_id)

    @app.route('/api/persons/<person_id>/photo', methods=['POST'])
    @require_auth
    def upload_photo(person_id):
        """multipart: file=<image>, visibility=everyone (the profile photo) | me (only you see it)"""
        f = request.files.get('file')
        data = f.read(8 * 1024 * 1024 + 1) if f else b''
        return _photo_call(photos.upload, _actor(), person_id, data, request.form.get('visibility', 'everyone'))

    @app.route('/api/persons/<person_id>/photo', methods=['DELETE'])
    @require_auth
    def delete_photo(person_id):
        return _photo_call(photos.remove, _actor(), person_id, request.args.get('visibility', 'everyone'))

    @app.route('/api/persons/<person_id>/profile-links', methods=['PUT'])
    @require_auth
    def put_profile_links(person_id):
        data = request.get_json(silent=True) or {}
        return _photo_call(photos.set_links, _actor(), person_id, data.get('links', []))

    @app.route('/api/persons/<person_id>/ai-photo/sources', methods=['GET'])
    @require_auth
    def ai_photo_sources(person_id):
        return _photo_call(photos.sources, _actor(), person_id)

    @app.route('/api/persons/<person_id>/ai-photo/generate', methods=['POST'])
    @require_auth
    def ai_photo_generate(person_id):
        return _photo_call(photos.generate, _actor(), person_id, request.get_json(silent=True) or {})

    @app.route('/api/persons/<person_id>/ai-photo/options', methods=['GET'])
    @require_auth
    def ai_photo_options(person_id):
        """The controls for imagining this person: models, styles, expressions, features, a starting age."""
        return _photo_call(photos.options, _actor(), person_id)

    @app.route('/api/persons/<person_id>/ai-photo', methods=['POST'])
    @require_auth
    def ai_photo_save(person_id):
        data = request.get_json(silent=True) or {}
        return _photo_call(photos.save_ai, _actor(), person_id, data.get('draftId') or '',
                           data.get('visibility') or 'everyone')

    @app.route('/api/persons/<person_id>/ai-photo', methods=['DELETE'])
    @require_auth
    def ai_photo_delete(person_id):
        return _photo_call(photos.delete_ai, _actor(), person_id)

    @app.route('/', methods=['GET'])
    def root():
        """The web app when it has been built (api/frontend.py), else the health check."""
        from api import frontend
        if frontend.built():
            return frontend.index_response()
        return redirect('/api/health', code=302)

    @app.route('/api/health', methods=['GET'])
    def health_check():
        from config.config import Config
        return jsonify({'status': 'healthy', 'environment': Config.APP_ENV}), 200

    # Person routes
    @app.route('/api/persons', methods=['GET'])
    @require_auth
    def get_all_persons():
        """Get all persons - for backward compatibility, returns all (including private)"""
        try:
            persons = visibility.only_visible(neo4j_service, _actor(), neo4j_service.get_all_persons(),
                                              key=lambda p: p.id)
            return jsonify([p.to_dict() for p in persons]), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/search', methods=['GET'])
    @require_auth
    def search_persons():
        """Search persons with privacy filtering"""
        try:
            # Check if request includes admin flag (could be extended for auth)
            include_private = request.args.get('includePrivate', 'false').lower() == 'true'
            # Pass current user ID for privacy filtering
            persons = neo4j_service.search_persons(
                requesting_user_id=request.current_user.id,
                include_private=include_private
            )
            out = visibility.only_visible(neo4j_service, _actor(), [p.to_dict() for p in persons])
            mine = photos.private_photos(request.current_user.id, [p['id'] for p in out])
            for p in out:
                if p['id'] in mine:
                    p.update(Photos.shown({}, mine[p['id']]))
            return jsonify(out), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>', methods=['GET'])
    @require_auth
    def get_person(person_id):
        try:
            # Pass current user ID for privacy filtering
            person = neo4j_service.get_person(person_id, requesting_user_id=request.current_user.id)
            if person:
                out = person.to_dict()
                out['pictures'] = photos.view(request.current_user.id, person_id)
                out['photoUrl'] = out['pictures']['photoUrl']
                return jsonify(out), 200
            return jsonify({'error': 'Person not found'}), 404
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons', methods=['POST'])
    @require_auth
    def create_person():
        try:
            data = request.get_json(silent=True) or {}
            data.pop('claimedBy', None)  # profiles are claimed through the claim flow, not on creation
            person = neo4j_service.create_person(data, _actor())
            return jsonify(person.to_dict()), 201
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    # Fields anyone signed in may change on someone else's claimed profile: only links,
    # which have their own confirm/reject rules. Details belong to the profile's owner.
    LINK_FIELDS = {'parent1', 'parent2', 'children', 'spouse'}

    @app.route('/api/persons/<person_id>', methods=['PUT'])
    @require_auth
    def update_person(person_id):
        try:
            user_id = request.current_user.id
            data = request.get_json(silent=True) or {}
            data.pop('userId', None)
            person = neo4j_service.get_person(person_id, requesting_user_id=user_id)
            if not person:
                return jsonify({'error': 'Person not found'}), 404
            owner = person.claimed_by

            if 'claimedBy' in data:
                if data['claimedBy'] == owner:
                    data.pop('claimedBy')
                else:  # becoming someone in the tree takes an invite from a relative
                    return jsonify({'error': 'Profiles are claimed only through an invite link from a relative'}), 403

            if 'isPrivate' in data and owner != user_id:
                return jsonify({'error': 'Only the profile owner can change its privacy'}), 403

            if 'photoUrl' in data:
                why = photos.can_edit_public(user_id, person_id)
                if why:
                    return jsonify({'error': why}), 403
                if data['photoUrl'] and not str(data['photoUrl']).startswith(('https://', 'http://', '/api/photos/')):
                    return jsonify({'error': 'photoUrl must be a web address'}), 400

            details = [k for k in data if k not in LINK_FIELDS]
            if owner and owner != user_id:
                if details:
                    return jsonify({'error': 'Only the owner of this profile can change its details',
                                    'fields': details}), 403
            elif not owner and details:
                why = stewardship.edit_blocker(person_id, user_id, details)
                if why:
                    return jsonify({'error': why, 'fields': details}), 403

            updated = neo4j_service.update_person(person_id, data, user_id)
            if updated:
                return jsonify(updated.to_dict()), 200
            return jsonify({'error': 'Person not found'}), 404
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    # ---- Looking after a profile: history, and for the deceased a steward and disputes ----
    # (rules: services/stewardship.py)
    def _visible_or_404(person_id, user_id):
        if not neo4j_service.get_person(person_id, requesting_user_id=user_id):
            raise CareError('Person not found', 404)

    def _care_call(fn):
        try:
            return fn()
        except CareError as e:
            return jsonify({'error': str(e)}), e.status
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/care', methods=['GET'])
    @require_auth
    def person_care(person_id):
        """Who may edit, the steward, open disputes and the change history."""
        uid = request.current_user.id

        def run():
            _visible_or_404(person_id, uid)
            return jsonify(stewardship.care(person_id, uid)), 200
        return _care_call(run)

    @app.route('/api/persons/<person_id>/steward', methods=['POST'])
    @require_auth
    def person_steward(person_id):
        """Body {action: 'take'} or {action: 'handover', toUserId}."""
        uid = request.current_user.id
        data = request.get_json(silent=True) or {}

        def run():
            _visible_or_404(person_id, uid)
            if data.get('action') == 'take':
                stewardship.take_over(person_id, uid)
            elif data.get('action') == 'handover':
                stewardship.hand_over(person_id, uid, data.get('toUserId'))
            else:
                raise CareError("action must be 'take' or 'handover'", 400)
            return jsonify(stewardship.care(person_id, uid)), 200
        return _care_call(run)

    @app.route('/api/persons/<person_id>/disputes', methods=['POST'])
    @require_auth
    def person_dispute(person_id):
        """Body {field, value, note?}: propose another value for a detail."""
        uid = request.current_user.id
        data = request.get_json(silent=True) or {}

        def run():
            _visible_or_404(person_id, uid)
            stewardship.open_dispute(person_id, uid, data.get('field'), data.get('value'), data.get('note') or '')
            return jsonify(stewardship.care(person_id, uid)), 201
        return _care_call(run)

    @app.route('/api/persons/<person_id>/disputes/<dispute_id>', methods=['POST'])
    @require_auth
    def person_settle(person_id, dispute_id):
        """Body {decision: 'accept' | 'keep' | 'withdraw'}."""
        uid = request.current_user.id
        data = request.get_json(silent=True) or {}

        def run():
            _visible_or_404(person_id, uid)
            stewardship.settle(person_id, dispute_id, uid, data.get('decision'))
            return jsonify(stewardship.care(person_id, uid)), 200
        return _care_call(run)

    @app.route('/api/persons/<person_id>/history/<edit_id>/undo', methods=['POST'])
    @require_auth
    def person_undo(person_id, edit_id):
        """Put back what a change replaced (recorded as a new change)."""
        uid = request.current_user.id

        def run():
            person = neo4j_service.get_person(person_id, requesting_user_id=uid)
            if not person:
                raise CareError('Person not found', 404)
            if person.claimed_by and person.claimed_by != uid:
                raise CareError('Only the owner of this profile can change its details')
            back = stewardship.undo(person_id, edit_id, uid)
            if not person.claimed_by:
                why = stewardship.edit_blocker(person_id, uid, list(back))
                if why:
                    raise CareError(why)
            neo4j_service.update_person(person_id, back, uid, undoes=edit_id)
            return jsonify(stewardship.care(person_id, uid)), 200
        return _care_call(run)

    @app.route('/api/persons/<person_id>', methods=['DELETE'])
    @require_auth
    def delete_person(person_id):
        """Delete a person and their links (rules: Neo4jService.deletion_blocker)."""
        try:
            user_id = request.current_user.id
            person = neo4j_service.get_person(person_id, requesting_user_id=user_id)
            if not person:
                return jsonify({'error': 'Person not found'}), 404
            blocker = neo4j_service.deletion_blocker(person_id, user_id)
            if blocker:
                return jsonify({'error': blocker}), 403
            if neo4j_service.delete_person(person_id):
                return jsonify({'message': 'Person deleted'}), 200
            return jsonify({'error': 'Person not found'}), 404
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/toggle-privacy', methods=['POST'])
    @require_auth
    def toggle_person_privacy(person_id):
        """Toggle privacy setting for a person (requires ownership)"""
        try:
            data = request.get_json()

            if 'userId' not in data:
                return jsonify({'error': 'userId is required'}), 400

            person = neo4j_service.toggle_privacy(person_id, data['userId'])

            if person:
                return jsonify({
                    'success': True,
                    'person': person.to_dict(),
                    'message': f"Privacy {'enabled' if person.is_private else 'disabled'}"
                }), 200
            else:
                return jsonify({'error': 'Not authorized or person not found'}), 403
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    # Relationship routes
    @app.route('/api/relationships', methods=['POST'])
    @require_auth
    def create_relationship():
        try:
            data = request.get_json()
            relationship = neo4j_service.create_relationship(data, _actor())
            return jsonify(relationship.to_dict()), 201
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/relationships/person/<person_id>', methods=['GET'])
    @require_auth
    def get_person_relationships(person_id):
        try:
            relationships = neo4j_service.get_relationships_for_person(person_id)
            return jsonify([r.to_dict() for r in relationships]), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/relationships/<rel_id>', methods=['DELETE'])
    @require_auth
    def delete_relationship(rel_id):
        try:
            success = neo4j_service.delete_relationship(rel_id, _actor())
            if success:
                return jsonify({'message': 'Relationship removed'}), 200
            return jsonify({'error': 'Relationship not found'}), 404
        except ValueError as e:
            return jsonify({'error': str(e)}), 403
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    # User routes
    @app.route('/api/auth/register', methods=['POST'])
    def register():
        if not Config.PASSWORD_LOGIN:
            return jsonify({'error': 'Please sign in with Google', 'useGoogle': True}), 403
        try:
            data = request.get_json()

            # Validate required fields
            required_fields = ['email', 'password', 'firstName', 'lastName', 'birthday']
            for field in required_fields:
                if field not in data:
                    return jsonify({'error': f'Missing required field: {field}'}), 400

            # Check if user already exists
            existing_user = neo4j_service.get_user_by_email(data['email'])
            if existing_user:
                return jsonify({'error': 'User already exists'}), 400

            # Create user (with phone if provided)
            user = neo4j_service.create_user(data)

            # Search for matching person nodes by email, phone, then name/birthday
            all_persons = neo4j_service.get_all_persons()
            matched_person = None
            match_type = None  # 'email', 'phone', or 'name_birthday'

            # First priority: email match (most reliable - auto-claim with verification)
            for person in all_persons:
                if not person.claimed_by:
                    person_email = person.misc.get('email') if isinstance(person.misc, dict) else None
                    if person_email and person_email.lower() == data['email'].lower():
                        matched_person = person
                        match_type = 'email'
                        break

            # Second priority: phone match (high confidence - auto-claim with pending verification)
            if not matched_person and data.get('phone'):
                for person in all_persons:
                    if not person.claimed_by:
                        person_phone = person.misc.get('phone') if isinstance(person.misc, dict) else None
                        if person_phone and person_phone == data['phone']:
                            matched_person = person
                            match_type = 'phone'
                            break

            # Third priority: name + birthday match (lower confidence - require manual claim)
            if not matched_person:
                for person in all_persons:
                    if (person.first_name.lower() == data['firstName'].lower() and
                        person.last_name.lower() == data['lastName'].lower() and
                        person.birthday == data['birthday'] and
                        not person.claimed_by):
                        matched_person = person
                        match_type = 'name_birthday'
                        break

            if matched_person and match_type == 'email':
                # Email matched - auto-claim but require email verification
                misc_update = matched_person.misc.copy() if isinstance(matched_person.misc, dict) else {}
                misc_update['emailVerified'] = False  # Will be true after verification
                neo4j_service.update_person(matched_person.id, {
                    'claimedBy': user.id,
                    'misc': misc_update
                })
                matched_person.claimed_by = user.id

                # Send verification email
                token = VerificationService.create_email_token(user.id, data['email'])
                EmailService.send_verification_email(
                    to_email=data['email'],
                    verification_token=token,
                    user_name=data['firstName']
                )

                response = user.to_dict()
                response['person'] = matched_person.to_dict()
                response['requiresClaim'] = False
                response['autoClaimed'] = True
                response['verificationStatus'] = 'email_pending'
                response['message'] = 'Verification email sent! Please check your inbox.'
                response['token'] = issue_token(user.id)
                return jsonify(response), 201

            elif matched_person and match_type == 'phone':
                # Phone matched - auto-claim with phone pending verification
                misc_update = matched_person.misc.copy() if isinstance(matched_person.misc, dict) else {}
                misc_update['phoneVerified'] = False
                neo4j_service.update_person(matched_person.id, {
                    'claimedBy': user.id,
                    'misc': misc_update
                })
                matched_person.claimed_by = user.id

                response = user.to_dict()
                response['person'] = matched_person.to_dict()
                response['requiresClaim'] = False
                response['autoClaimed'] = True
                response['verificationStatus'] = 'phone_pending'
                response['token'] = issue_token(user.id)
                return jsonify(response), 201

            elif matched_person:
                # Name/birthday matched - require manual claim
                response = user.to_dict()
                response['matchedPerson'] = matched_person.to_dict()
                response['requiresClaim'] = True
                response['verificationStatus'] = 'manual_claim_required'
                response['token'] = issue_token(user.id)
                return jsonify(response), 201

            else:
                # No match found - automatically create and link person node
                person_misc = {
                    'email': data['email'],
                    'emailVerified': False  # Will be true after verification
                }
                if data.get('phone'):
                    person_misc['phone'] = data['phone']

                person_data = {
                    'firstName': data['firstName'],
                    'lastName': data['lastName'],
                    'birthday': data['birthday'],
                    'claimedBy': user.id,
                    'misc': person_misc
                }
                person = neo4j_service.create_person(person_data)

                # Send verification email
                token = VerificationService.create_email_token(user.id, data['email'])
                EmailService.send_verification_email(
                    to_email=data['email'],
                    verification_token=token,
                    user_name=data['firstName']
                )

                response = user.to_dict()
                response['person'] = person.to_dict()
                response['requiresClaim'] = False
                response['verificationStatus'] = 'email_pending'
                response['message'] = 'Account created! Please check your email to verify your address.'
                response['token'] = issue_token(user.id)
                return jsonify(response), 201
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/auth/login', methods=['POST'])
    def login():
        if not Config.PASSWORD_LOGIN:
            return jsonify({'error': 'Please sign in with Google', 'useGoogle': True}), 403
        try:
            data = request.get_json()

            if 'email' not in data or 'password' not in data:
                return jsonify({'error': 'Email and password required'}), 400

            user = neo4j_service.authenticate_user(data['email'], data['password'])
            if user:
                return jsonify({'success': True, 'user': {**user.to_dict(), 'token': issue_token(user.id)}}), 200
            else:
                return jsonify({'error': 'Invalid credentials'}), 401
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/auth/config', methods=['GET'])
    def auth_config():
        """Which sign-in methods this server offers. A Google client id is public by design."""
        return jsonify({'googleClientId': google_auth.client_id(),
                        'firebase': phone_auth.web_config(),
                        'passwordLogin': Config.PASSWORD_LOGIN}), 200

    @app.route('/api/auth/google', methods=['POST'])
    def google_login():
        """Sign in with a Google ID token (rules: services/google_auth.py)."""
        data = request.get_json(silent=True) or {}
        try:
            claims = google_auth.check_token(data.get('credential'))
            node, created = google_auth.sign_in(neo4j_service, claims)
        except google_auth.GoogleAuthError as e:
            return jsonify({'error': str(e)}), e.status
        user = neo4j_service.get_user_by_id(node['id'])
        if not user:
            return jsonify({'error': 'Could not load your account'}), 500
        return jsonify({'success': True, 'created': created,
                        'user': {**user.to_dict(), 'token': issue_token(user.id)}}), 200

    @app.route('/api/auth/google/link', methods=['POST'])
    @require_auth
    def google_link():
        """Add a Google account to the signed-in account (e.g. one made with a phone number)."""
        data = request.get_json(silent=True) or {}
        try:
            claims = google_auth.check_token(data.get('credential'))
        except google_auth.GoogleAuthError as e:
            return jsonify({'error': str(e)}), e.status
        return _link_or_merge(lambda uid: google_auth.link(neo4j_service, uid, claims),
                              google_auth.GoogleAuthError, data.get('merge') is True)

    @app.route('/api/auth/phone', methods=['POST'])
    def phone_login():
        """Sign in with a Firebase phone ID token (rules: services/phone_auth.py).
        A number we don't know yet gets {needName: true}; post again with firstName/lastName."""
        data = request.get_json(silent=True) or {}
        try:
            claims = phone_auth.check_token(data.get('idToken'))
            node, created = phone_auth.sign_in(neo4j_service, claims, data.get('firstName'), data.get('lastName'))
        except phone_auth.PhoneAuthError as e:
            return jsonify({'error': str(e)}), e.status
        if node is None:
            return jsonify({'needName': True, 'phone': claims['phone_number']}), 200
        user = neo4j_service.get_user_by_id(node['id'])
        if not user:
            return jsonify({'error': 'Could not load your account'}), 500
        return jsonify({'success': True, 'created': created,
                        'user': {**user.to_dict(), 'token': issue_token(user.id)}}), 200

    @app.route('/api/auth/phone/link', methods=['POST'])
    @require_auth
    def phone_link():
        """Add a verified phone number to the signed-in account, to sign in with it later."""
        data = request.get_json(silent=True) or {}
        try:
            claims = phone_auth.check_token(data.get('idToken'))
        except phone_auth.PhoneAuthError as e:
            return jsonify({'error': str(e)}), e.status
        return _link_or_merge(lambda uid: phone_auth.link(neo4j_service, uid, claims),
                              phone_auth.PhoneAuthError, data.get('merge') is True)

    def _link_or_merge(link, error_type, merge: bool):
        """Add a sign-in to this account. If it already has an account of its own, the person
        has now proved both are theirs: say so (canMerge), and join them when asked again with
        merge: true (rules: services/account_merge.py)."""
        me, note, merged = request.current_user.id, None, False
        try:
            link(me)
        except error_type as e:
            other = getattr(e, 'other_id', None)
            if not other:
                return jsonify({'error': str(e)}), e.status
            if not merge:
                return jsonify({'error': str(e), 'canMerge': True,
                                'other': account_merge.summary(neo4j_service, other)}), 409
            try:
                result = account_merge.merge(neo4j_service, me, other)
                me, note, merged = result['userId'], result['note'], True
                link(me)  # anything the other account lacked (e.g. an email-only account)
            except account_merge.MergeError as m:
                return jsonify({'error': str(m)}), m.status
            except error_type as e2:
                return jsonify({'error': str(e2)}), e2.status
        user = neo4j_service.get_user_by_id(me)
        return jsonify({'success': True, 'merged': merged, 'note': note,
                        'user': {**user.to_dict(), 'token': issue_token(user.id)}}), 200

    @app.route('/api/auth/verify-email/<token>', methods=['GET'])
    def verify_email(token):
        """Verify email address with token from email link"""
        try:
            # Verify the token
            result = VerificationService.verify_email_token(token)

            if not result:
                return jsonify({
                    'error': 'Invalid or expired verification link',
                    'message': 'This link may have already been used or has expired. Please request a new verification email.'
                }), 400

            # Get user
            user = neo4j_service.get_user_by_id(result['user_id'])
            if not user:
                return jsonify({'error': 'User not found'}), 404

            # Update user's email verified status
            # Find person claimed by this user
            all_persons = neo4j_service.get_all_persons()
            user_person = None
            for person in all_persons:
                if person.claimed_by == user.id:
                    user_person = person
                    break

            if user_person:
                # Update person's misc to set emailVerified: true
                misc_update = user_person.misc.copy() if isinstance(user_person.misc, dict) else {}
                misc_update['emailVerified'] = True
                neo4j_service.update_person(user_person.id, {'misc': misc_update})

            return jsonify({
                'success': True,
                'message': 'Email verified successfully!',
                'user': user.to_dict()
            }), 200

        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/auth/resend-verification', methods=['POST'])
    def resend_verification():
        """Resend verification email"""
        try:
            data = request.get_json()

            if 'email' not in data:
                return jsonify({'error': 'Email is required'}), 400

            # Get user by email
            user = neo4j_service.get_user_by_email(data['email'])
            if not user:
                return jsonify({'error': 'User not found'}), 404

            # Check if already verified
            all_persons = neo4j_service.get_all_persons()
            for person in all_persons:
                if person.claimed_by == user.id:
                    if isinstance(person.misc, dict) and person.misc.get('emailVerified'):
                        return jsonify({'error': 'Email already verified'}), 400

            # Create new token
            token = VerificationService.create_email_token(user.id, data['email'])

            # Send verification email
            EmailService.send_verification_email(
                to_email=data['email'],
                verification_token=token,
                user_name=user.first_name
            )

            return jsonify({
                'success': True,
                'message': 'Verification email sent! Please check your inbox.'
            }), 200

        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/auth/verification-status', methods=['GET'])
    @require_auth
    def verification_status():
        """Check email verification status for current user"""
        try:
            user = request.current_user

            # Find person claimed by this user
            all_persons = neo4j_service.get_all_persons()
            for person in all_persons:
                if person.claimed_by == user.id:
                    email_verified = isinstance(person.misc, dict) and person.misc.get('emailVerified', False)
                    return jsonify({
                        'emailVerified': email_verified,
                        'email': user.email
                    }), 200

            return jsonify({
                'emailVerified': False,
                'email': user.email
            }), 200

        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/assistant', methods=['POST'])
    @require_auth
    def assistant_ask():
        data = request.get_json(silent=True) or {}
        message = (data.get('message') or '').strip()
        if not message:
            return jsonify({'error': 'message is required'}), 400
        if len(message) > MAX_ASSISTANT_CHARS:
            return jsonify({'error': f'Please keep messages under {MAX_ASSISTANT_CHARS:,} characters'}), 400
        history = data.get('history') if isinstance(data.get('history'), list) else []
        uid = request.current_user.id
        _log(uid, 'user', message)
        try:
            out = family_assistant.handle(uid, message, history)
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        pending = out.get('pending') or {}
        _log(uid, 'assistant', out.get('reply'), results=out.get('results'), pending_id=pending.get('id'),
             preview=pending.get('preview'), changed=out.get('changed'))
        return jsonify(out), 200

    @app.route('/api/assistant/confirm', methods=['POST'])
    @require_auth
    def assistant_confirm():
        data = request.get_json(silent=True) or {}
        uid = request.current_user.id
        out = family_assistant.confirm(uid, data.get('planId'))
        _log(uid, 'assistant', out.get('reply'), results=out.get('results'), changed=out.get('changed'))
        return jsonify(out), 200

    @app.route('/api/assistant/cancel', methods=['POST'])
    @require_auth
    def assistant_cancel():
        uid = request.current_user.id
        out = family_assistant.cancel(uid)
        _log(uid, 'assistant', out.get('reply'))
        return jsonify(out), 200

    # Each person's own conversation with the assistant, kept so they can look back at it
    def _log(uid, role, text, **extra):
        try:
            chat_log.add(uid, role, text, **extra)
        except Exception:  # losing a log line must never lose the answer
            logging.getLogger(__name__).exception('could not save an assistant message')

    @app.route('/api/assistant/history', methods=['GET'])
    @require_auth
    def assistant_history():
        uid = request.current_user.id
        waiting = family_assistant.pending_for(uid)
        return jsonify({'messages': chat_log.recent(uid),
                        'pendingId': waiting['id'] if waiting else None}), 200

    @app.route('/api/assistant/history', methods=['DELETE'])
    @require_auth
    def assistant_history_clear():
        return jsonify({'removed': chat_log.clear(request.current_user.id)}), 200

    @app.route('/api/assistant/status', methods=['GET'])
    @require_auth
    def assistant_status():
        return jsonify(assistant_module.status()), 200

    # Link verification
    def _link_route(fn, *args):
        try:
            return jsonify(fn(*args)), 200
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/links/review', methods=['GET'])
    @require_auth
    def review_links():
        return _link_route(neo4j_service.review_links, _actor())

    @app.route('/api/links/<link_id>', methods=['GET'])
    @require_auth
    def get_link(link_id):
        return _link_route(neo4j_service.get_link, link_id, _actor())

    @app.route('/api/links/<link_id>/confirm', methods=['POST'])
    @require_auth
    def confirm_link(link_id):
        return _link_route(neo4j_service.confirm_link, link_id, _actor())

    @app.route('/api/links/<link_id>/reject', methods=['POST'])
    @require_auth
    def reject_link(link_id):
        note = (request.get_json(silent=True) or {}).get('note')
        return _link_route(neo4j_service.reject_link, link_id, _actor(), note)

    @app.route('/api/links/<link_id>/restore', methods=['POST'])
    @require_auth
    def restore_link(link_id):
        return _link_route(neo4j_service.restore_link, link_id, _actor())

    @app.route('/api/links/<link_id>/cite', methods=['POST'])
    @require_auth
    def cite_link(link_id):
        citation = (request.get_json(silent=True) or {}).get('citation')
        return _link_route(neo4j_service.cite_link, link_id, _actor(), citation)

    @app.route('/api/links/<link_id>/resolve', methods=['POST'])
    @require_auth
    def resolve_link(link_id):
        keep = (request.get_json(silent=True) or {}).get('keep')
        return _link_route(neo4j_service.resolve_competing, link_id, _actor(), keep)

    # Duplicate people: suggestions, approved one pair at a time
    @app.route('/api/persons/<person_id>/merge-suggestions', methods=['GET'])
    @require_auth
    def merge_suggestions(person_id):
        return _link_route(neo4j_service.find_merge_suggestions, person_id, _actor())

    @app.route('/api/merges', methods=['POST'])
    @require_auth
    def approve_merge():
        body = request.get_json(silent=True) or {}
        return _link_route(neo4j_service.merge_persons, body.get('keepId'), body.get('duplicateId'), _actor())

    @app.route('/api/merges/dismiss', methods=['POST'])
    @require_auth
    def dismiss_merge():
        body = request.get_json(silent=True) or {}
        return _link_route(neo4j_service.dismiss_merge, body.get('keepId'), body.get('duplicateId'), _actor())

    @app.route('/api/merge-duplicates/<person_id>', methods=['POST'])
    @require_auth
    def merge_duplicates(person_id):
        try:
            result = neo4j_service.merge_duplicate_nodes(person_id)
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/collapse-tree/<person_id>', methods=['POST'])
    @require_auth
    def collapse_tree(person_id):
        """
        Collapse the tree by merging all duplicate descendants of a person.
        This finds all descendants and merges any duplicates into single nodes.
        """
        try:
            result = neo4j_service.collapse_tree(person_id)
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    # Invitation routes
    # ---- Invites: the only way to become someone already in the tree (rules: services/invites.py)
    def _invite_call(fn):
        try:
            return jsonify(fn()), 200
        except InviteError as e:
            return jsonify({'error': str(e)}), e.status
        except ValueError as e:
            return jsonify({'error': str(e)}), 400

    @app.route('/api/me/start', methods=['POST'])
    @require_auth
    def start_my_tree():
        """An account with no profile starts its own tree: a new profile, theirs."""
        user = request.current_user
        if neo4j_service.find_person_claimed_by(user.id):
            return jsonify({'error': 'You already have a profile'}), 409
        data = request.get_json(silent=True) or {}
        first = (data.get('firstName') or user.first_name or '').strip()[:60]
        if not first:
            return jsonify({'error': 'firstName is required'}), 400
        person = neo4j_service.create_person({
            'firstName': first, 'lastName': (data.get('lastName') or user.last_name or '').strip()[:60],
            'gender': data.get('gender') or None, 'birthday': '', 'claimedBy': user.id}, user.id)
        return jsonify(person.to_dict()), 201

    @app.route('/api/persons/<person_id>/invite', methods=['GET'])
    @require_auth
    def invite_allowed(person_id):
        why = invites.blocker(person_id, request.current_user.id)
        return jsonify({'canInvite': why is None, 'whyNot': why}), 200

    @app.route('/api/persons/<person_id>/invite', methods=['POST'])
    @require_auth
    def invite_create(person_id):
        return _invite_call(lambda: invites.create(person_id, request.current_user.id))

    @app.route('/api/invites/<token>', methods=['GET'])
    @optional_auth
    def invite_info(token):
        user = getattr(request, 'current_user', None)
        return _invite_call(lambda: invites.info(token, user.id if user else None))

    @app.route('/api/invites/<token>/accept', methods=['POST'])
    @require_auth
    def invite_accept(token):
        return _invite_call(lambda: invites.accept(token, request.current_user.id))

    @app.route('/api/invites/<token>', methods=['DELETE'])
    @require_auth
    def invite_cancel(token):
        return _invite_call(lambda: invites.cancel(token, request.current_user.id))

    # ---- "Is this you?": a relative recorded your number or email (rules: services/contact_match.py)
    def _match_call(fn):
        try:
            return jsonify(fn()), 200
        except MatchError as e:
            return jsonify({'error': str(e)}), e.status

    @app.route('/api/contact-matches', methods=['GET'])
    @require_auth
    def contact_matches_list():
        return _match_call(lambda: contact_matches.for_user(request.current_user.id))

    @app.route('/api/contact-matches/<match_id>', methods=['POST'])
    @require_auth
    def contact_match_answer(match_id):
        yes = (request.get_json(silent=True) or {}).get('yes')
        if not isinstance(yes, bool):
            return jsonify({'error': 'Say yes or no'}), 400
        return _match_call(lambda: contact_matches.answer(match_id, request.current_user.id, yes))

    @app.route('/api/contact-matches/<match_id>/seen', methods=['POST'])
    @require_auth
    def contact_match_seen(match_id):
        return _match_call(lambda: contact_matches.seen(match_id, request.current_user.id))

    # Parent claim routes
    @app.route('/api/parent-claims', methods=['POST'])
    @require_auth
    def create_parent_claim():
        try:
            data = request.get_json()

            # Validate required fields
            required = ['userId', 'requesterPersonId', 'requestedParentId', 'parentSlot']
            for field in required:
                if field not in data:
                    return jsonify({'error': f'Missing required field: {field}'}), 400

            if data['parentSlot'] not in [1, 2]:
                return jsonify({'error': 'parentSlot must be 1 or 2'}), 400

            claim = neo4j_service.create_parent_claim(
                data['userId'],
                data['requesterPersonId'],
                data['requestedParentId'],
                data['parentSlot']
            )

            if claim:
                return jsonify(claim.to_dict()), 201
            else:
                return jsonify({'error': 'Failed to create claim (may already exist or persons not found)'}), 400
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/parent-claims/pending/<person_id>', methods=['GET'])
    @require_auth
    def get_pending_claims(person_id):
        try:
            claims = neo4j_service.get_pending_parent_claims(person_id)
            return jsonify([c.to_dict() for c in claims]), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/parent-claims/<claim_id>/accept', methods=['POST'])
    @require_auth
    def accept_claim(claim_id):
        try:
            data = request.get_json()

            if 'userId' not in data:
                return jsonify({'error': 'userId is required'}), 400

            result = neo4j_service.accept_parent_claim(claim_id, data['userId'])

            if 'success' in result and result['success']:
                return jsonify(result), 200
            else:
                return jsonify(result), 403
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/parent-claims/<claim_id>/reject', methods=['POST'])
    @require_auth
    def reject_claim(claim_id):
        try:
            data = request.get_json()

            if 'userId' not in data:
                return jsonify({'error': 'userId is required'}), 400

            result = neo4j_service.reject_parent_claim(claim_id, data['userId'])

            if 'success' in result and result['success']:
                return jsonify(result), 200
            else:
                return jsonify(result), 403
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    # Child claim routes (parent claiming child)
    @app.route('/api/child-claims', methods=['POST'])
    @require_auth
    def create_child_claim():
        try:
            data = request.get_json()

            # Validate required fields
            required = ['userId', 'requesterParentId', 'requestedChildId', 'parentSlot']
            for field in required:
                if field not in data:
                    return jsonify({'error': f'Missing required field: {field}'}), 400

            if data['parentSlot'] not in [1, 2]:
                return jsonify({'error': 'parentSlot must be 1 or 2'}), 400

            claim = neo4j_service.create_child_claim(
                data['userId'],
                data['requesterParentId'],
                data['requestedChildId'],
                data['parentSlot']
            )

            if claim:
                return jsonify(claim.to_dict()), 201
            else:
                return jsonify({'error': 'Failed to create claim (may already exist or persons not found)'}), 400
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/child-claims/pending/<person_id>', methods=['GET'])
    @require_auth
    def get_pending_child_claims(person_id):
        try:
            claims = neo4j_service.get_pending_child_claims(person_id)
            return jsonify([c.to_dict() for c in claims]), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/child-claims/<claim_id>/accept', methods=['POST'])
    @require_auth
    def accept_child_claim(claim_id):
        try:
            data = request.get_json()

            if 'userId' not in data:
                return jsonify({'error': 'userId is required'}), 400

            result = neo4j_service.accept_child_claim(claim_id, data['userId'])

            if 'success' in result and result['success']:
                return jsonify(result), 200
            else:
                return jsonify(result), 403
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/child-claims/<claim_id>/reject', methods=['POST'])
    @require_auth
    def reject_child_claim(claim_id):
        try:
            data = request.get_json()

            if 'userId' not in data:
                return jsonify({'error': 'userId is required'}), 400

            result = neo4j_service.reject_child_claim(claim_id, data['userId'])

            if 'success' in result and result['success']:
                return jsonify(result), 200
            else:
                return jsonify(result), 403
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    # Parent/Child relationship retrieval routes
    @app.route('/api/persons/<person_id>/parents', methods=['GET'])
    @require_auth
    def get_parents(person_id):
        try:
            # Pass current user ID for hidden relationship filtering
            result = neo4j_service.return_parent(person_id, user_id=request.current_user.id)
            if 'error' in result:
                return jsonify(result), 404
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/children', methods=['GET'])
    @require_auth
    def get_children(person_id):
        try:
            # Pass current user ID for hidden relationship filtering
            result = neo4j_service.return_child(person_id, user_id=request.current_user.id)
            if 'error' in result:
                return jsonify(result), 404
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/siblings', methods=['GET'])
    @require_auth
    def get_siblings(person_id):
        try:
            result = neo4j_service.return_siblings(person_id)
            if 'error' in result:
                return jsonify(result), 404
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/step-siblings', methods=['GET'])
    @require_auth
    def get_step_siblings(person_id):
        try:
            result = neo4j_service.return_step_siblings(person_id)
            if 'error' in result:
                return jsonify(result), 404
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/ancestors', methods=['GET'])
    @require_auth
    def get_ancestors(person_id):
        try:
            # Get depth from query parameter, default to 1 (grandparents)
            depth = request.args.get('depth', default=1, type=int)

            result = neo4j_service.return_grandparents(person_id, depth)
            if 'error' in result:
                return jsonify(result), 404 if result['error'] == 'Person not found' else 400
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/uncles', methods=['GET'])
    @require_auth
    def get_uncles(person_id):
        try:
            # Get relationship filter from query parameter (0=all, 1=uncles, 2=aunts)
            relationship = request.args.get('relationship', default=0, type=int)

            result = neo4j_service.uncle_aunt(person_id, relationship)
            if 'error' in result:
                return jsonify(result), 404
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/step-parents', methods=['GET'])
    @require_auth
    def get_step_parents(person_id):
        try:
            result = neo4j_service.step_parent(person_id)
            if 'error' in result:
                return jsonify(result), 404
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    def _relationship_route(fn, *args):
        try:
            result = fn(*args)
            if 'error' in result:
                return jsonify(result), 404 if result['error'] == 'Person not found' else 400
            return jsonify(result), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/half-siblings', methods=['GET'])
    @require_auth
    def get_half_siblings(person_id):
        return _relationship_route(neo4j_service.return_half_siblings, person_id)

    @app.route('/api/persons/<person_id>/spouses', methods=['GET'])
    @require_auth
    def get_spouses(person_id):
        return _relationship_route(neo4j_service.return_spouses, person_id)

    @app.route('/api/persons/<person_id>/step-children', methods=['GET'])
    @require_auth
    def get_step_children(person_id):
        return _relationship_route(neo4j_service.step_children, person_id)

    @app.route('/api/persons/<person_id>/cousins', methods=['GET'])
    @require_auth
    def get_cousins(person_id):
        return _relationship_route(neo4j_service.return_cousins, person_id)

    @app.route('/api/persons/<person_id>/nieces-nephews', methods=['GET'])
    @require_auth
    def get_nieces_nephews(person_id):
        # relationship: 0=all, 1=nephews, 2=nieces
        return _relationship_route(neo4j_service.return_nieces_nephews, person_id,
                                   request.args.get('relationship', default=0, type=int))

    @app.route('/api/persons/<person_id>/descendants', methods=['GET'])
    @require_auth
    def get_descendants(person_id):
        # depth 1 = grandchildren, 2 = great-grandchildren, ...
        return _relationship_route(neo4j_service.return_descendants, person_id,
                                   request.args.get('depth', default=1, type=int))

    # Disconnect relationship routes
    @app.route('/api/persons/<person_id>/disconnect-parent', methods=['POST'])
    @require_auth
    def disconnect_parent(person_id):
        """Hide parent connection for user (soft delete)"""
        try:
            data = request.get_json()

            if 'userId' not in data or 'parentSlot' not in data:
                return jsonify({'error': 'userId and parentSlot required'}), 400

            # Verify user owns this person node
            person = neo4j_service.get_person(person_id)
            if not person or person.claimed_by != data['userId']:
                return jsonify({'error': 'Not authorized'}), 403

            # Get parent ID from slot
            parent_slot = data['parentSlot']  # 1 or 2
            if parent_slot == 1:
                hidden_parent_id = person.parent_1
            elif parent_slot == 2:
                hidden_parent_id = person.parent_2
            else:
                return jsonify({'error': 'Invalid parentSlot (must be 1 or 2)'}), 400

            if not hidden_parent_id:
                return jsonify({'error': 'No parent in that slot'}), 404

            # Hide the relationship (soft delete)
            result = neo4j_service.hide_relationship(
                user_id=data['userId'],
                person_id=person_id,
                hidden_person_id=hidden_parent_id,
                relationship_type='parent',
                parent_slot=parent_slot
            )

            if 'error' in result:
                return jsonify(result), 400

            return jsonify({'success': True, 'message': 'Parent hidden from your view'}), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/persons/<person_id>/disconnect-child/<child_id>', methods=['POST'])
    @require_auth
    def disconnect_child(person_id, child_id):
        """Hide child connection for user (soft delete)"""
        try:
            data = request.get_json()

            if 'userId' not in data:
                return jsonify({'error': 'userId required'}), 400

            # Verify user owns this person node
            person = neo4j_service.get_person(person_id)
            if not person or person.claimed_by != data['userId']:
                return jsonify({'error': 'Not authorized'}), 403

            # Verify child exists in children array
            if not person.children or child_id not in person.children:
                return jsonify({'error': 'Child not found'}), 404

            # Hide the relationship (soft delete)
            result = neo4j_service.hide_relationship(
                user_id=data['userId'],
                person_id=person_id,
                hidden_person_id=child_id,
                relationship_type='child',
                parent_slot=None
            )

            if 'error' in result:
                return jsonify(result), 400

            return jsonify({'success': True, 'message': 'Child hidden from your view'}), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500
