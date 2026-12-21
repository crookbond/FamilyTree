"""
Serve the built web app (frontend/dist, made by `npm run build`) from the same server as the
API, so a hosted install needs one process and one port. Any path that is not a file and not
under /api gets index.html, so the app's own routes (/dashboard, /verify-email/...) work on reload.

Built files under /assets have content hashes in their names, so browsers may keep them for a
year; index.html is always re-checked so a new build shows up at once.
"""
import os

from flask import abort, send_from_directory

DIST = os.path.abspath(os.getenv('FRONTEND_DIST') or os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'frontend', 'dist'))


def built() -> bool:
    return os.path.isfile(os.path.join(DIST, 'index.html'))


def index_response():
    resp = send_from_directory(DIST, 'index.html', max_age=0)
    resp.headers['Cache-Control'] = 'no-cache'
    return resp


def register_frontend(app):
    if not built():
        app.logger.info('No built frontend at %s; serving the API only', DIST)
        return

    @app.route('/<path:path>', methods=['GET'])
    def frontend_file(path):
        if path.startswith('api/'):
            abort(404)
        missing_asset = path.startswith('assets/')  # an old build's file: say so, don't serve the page
        full = os.path.normpath(os.path.join(DIST, path))
        if full.startswith(DIST + os.sep) and os.path.isfile(full):
            resp = send_from_directory(DIST, path)
            if path.startswith('assets/'):
                resp.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
            return resp
        if missing_asset:
            abort(404)
        return index_response()

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
        resp.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        # Google's sign-in popup talks back to this page, so allow popups from the same origin
        resp.headers.setdefault('Cross-Origin-Opener-Policy', 'same-origin-allow-popups')
        return resp
