"""Private admin portal at /admin: manage the conversations that come in through "Let's talk".

How it is locked down
  1. Admin does not exist (404, same as any missing page) until ~/admin_secrets.json has been created with admin_setup.py.
  2. Only browsers that have been PAIRED can see it. Pairing needs a one-time code that only admin_setup.py (run in your
     PythonAnywhere console) can create. A browser that is not paired gets a plain 404 for every admin address except the
     pairing page itself, which only accepts a valid, unexpired, single-use code.
  3. A paired browser must also sign in with the admin password.
  4. Sessions are short, every change needs a CSRF token, failed attempts are counted and locked out, and every admin
     page tells browsers and search engines not to store or index it.
"""
import csv
import hmac
import io
import json
import os
import secrets as pysecrets
import time
from email.utils import formataddr
from datetime import timedelta
from functools import wraps
from urllib.parse import urlparse

from flask import Blueprint, Response, abort, current_app, g, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.exceptions import NotFound

import github_backup
import mailer
import mailsync
import store

bp = Blueprint('admin', __name__, url_prefix='/admin')
SECRETS_PATH = os.environ.get('HJ_ADMIN_SECRETS', os.path.expanduser('~/admin_secrets.json'))
DEVICE_COOKIE = 'hj_dev'
APP_AGENT = 'HJPortalApp'          # the Android app adds this to its user agent
DEVICE_DAYS = 180
IDLE_SECONDS = 2 * 3600            # signed out after 2 hours without clicking anything
ABSOLUTE_SECONDS = 12 * 3600       # and after 12 hours no matter what
PER_PAGE = 25
CSP = ("default-src 'none'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
       "script-src 'self'; connect-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")


def configure(app):
    app.config.update(
        SESSION_COOKIE_NAME='hj_admin',
        PERMANENT_SESSION_LIFETIME=timedelta(seconds=ABSOLUTE_SECONDS),     # only used for the app: it stays signed in for up to 12 hours
        SESSION_COOKIE_PATH='/admin',
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',                  # Lax so the link in the notification email works; every change is a POST with a CSRF token anyway
        SESSION_COOKIE_SECURE=os.environ.get('HJ_ADMIN_INSECURE') != '1',    # the live site is https only; tests run over plain http
    )

    @app.errorhandler(405)
    def hide_admin_routes(err):
        # A form-only address (like /admin/bulk) would answer "405 method not allowed" to a stranger, which proves it exists.
        # Under /admin every such answer becomes the same plain "not found" as any missing page.
        return NotFound() if request.path.startswith('/admin') else err


def load_secrets():
    try:
        with open(SECRETS_PATH, encoding='utf-8') as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(cfg, dict) or not cfg.get('password_hash') or len(cfg.get('secret_key', '')) < 32:
        return None
    return cfg


def client_ip():
    """The address the proxy saw: the LAST X-Forwarded-For entry is the one the proxy added itself, so it cannot be faked by the visitor."""
    forwarded = request.headers.get('X-Forwarded-For', '')
    return (forwarded.split(',')[-1].strip() if forwarded else request.remote_addr) or 'unknown'


def is_https():
    return request.is_secure or request.headers.get('X-Forwarded-Proto', '') == 'https'


def device_serializer():
    return URLSafeTimedSerializer(g.cfg['secret_key'], salt='hj-device')


def paired_device():
    token = request.cookies.get(DEVICE_COOKIE)
    if not token:
        return None
    try:
        did = device_serializer().loads(token, max_age=DEVICE_DAYS * 86400)
    except BadSignature:
        return None
    return did if store.device_valid(did) else None


# ------------------------------------------------------------------ gate for every /admin address

@bp.before_request
def gate():
    cfg = load_secrets()
    if not cfg:
        abort(404)                                  # admin is switched off until admin_setup.py has been run
    g.cfg = cfg
    current_app.secret_key = cfg['secret_key']
    g.device = None
    g.in_app = APP_AGENT in request.headers.get('User-Agent', '')
    if request.endpoint == 'admin.pair':
        return                                      # the pairing page is how a new browser gets in
    g.device = paired_device()
    if not g.device:
        abort(404)                                  # an unpaired browser sees exactly what it would for any missing page


@bp.after_request
def lock_down_headers(resp):
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
    resp.headers['X-Frame-Options'] = 'DENY'
    resp.headers['Referrer-Policy'] = 'no-referrer'
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['Content-Security-Policy'] = CSP
    return resp


@bp.after_request
def copy_changes_to_github(resp):
    """After any change made in the website editor (and after a Playframe sync) copy it to GitHub, once the answer has been sent."""
    if request.method == 'POST' and resp.status_code < 400 and (request.path.startswith('/admin/site') or request.path == '/admin/playframe/done'):
        resp.call_on_close(github_backup.sync_if_due)
    return resp


def safe_next(target):
    if not target or not target.startswith('/admin') or target.startswith('//'):
        return url_for('admin.inbox')
    p = urlparse(target)
    return target if not p.scheme and not p.netloc else url_for('admin.inbox')


def csrf_token():
    if 'csrf' not in session:
        session['csrf'] = pysecrets.token_hex(16)
    return session['csrf']


def check_csrf():
    sent, real = request.form.get('csrf', ''), session.get('csrf', '')
    if not real or not hmac.compare_digest(sent.encode('utf-8'), real.encode('utf-8')):
        abort(400)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        t = time.time()
        if not (session.get('ok') and session.get('dev') == g.device and t - session.get('iat', 0) < ABSOLUTE_SECONDS
                and t - session.get('last', 0) < IDLE_SECONDS):
            session.clear()
            return redirect(url_for('admin.login', next=request.path if request.method == 'GET' else None))
        session['last'] = t
        if request.method == 'POST':
            check_csrf()
        return view(*args, **kwargs)
    return wrapper


def page(template, status=200, **ctx):
    ctx.setdefault('counts', None)
    ctx['in_app'] = getattr(g, 'in_app', False)
    ctx['csrf'] = csrf_token() if session.get('ok') else session.get('csrf', '')
    return render_template(template, **ctx), status


def with_counts(**ctx):
    ctx['counts'] = store.counts()
    return ctx


@bp.app_template_filter('ts')
def ts_filter(value):
    if not value:
        return 'earlier message'
    return value.replace('T', ' ').replace('Z', ' UTC')


# ------------------------------------------------------------------ pairing and sign-in

@bp.route('/pair', methods=['GET', 'POST'])
def pair():
    ip = client_ip()
    if request.method == 'GET':
        return page('admin/pair.html')
    locked = store.count_attempts('pair', ip, 600) >= 5 or store.count_attempts('pair', None, 3600) >= 40
    if locked:
        return page('admin/pair.html', 429, error='Too many wrong codes. Please wait a few minutes and try again.')
    if not store.consume_pair_code(g.cfg['secret_key'], request.form.get('code', '')):
        store.add_attempt('pair', ip)
        time.sleep(0.4)
        return page('admin/pair.html', 400, error='That code is not valid, has expired or was already used.')
    default_label = 'My phone' if g.in_app else 'This PC'
    label = (request.form.get('label') or default_label).strip()[:40] or default_label
    did = store.create_device(label, request.headers.get('User-Agent', ''))
    store.clear_attempts('pair', ip)
    resp = redirect(url_for('admin.login'))
    resp.set_cookie(DEVICE_COOKIE, device_serializer().dumps(did), max_age=DEVICE_DAYS * 86400, httponly=True,
                    secure=is_https(), samesite='Lax', path='/admin')
    return resp


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        csrf_token()
        return page('admin/login.html', next=request.args.get('next', ''))
    check_csrf()
    ip = client_ip()
    if store.count_attempts('login', ip, 900) >= 5 or store.count_attempts('login', None, 3600) >= 20:
        return page('admin/login.html', 429, next='', error='Too many wrong passwords. Please wait a while and try again.')
    if not store.check_password(request.form.get('password', ''), g.cfg['password_hash']):
        store.add_attempt('login', ip)
        time.sleep(0.4)
        return page('admin/login.html', 401, next=request.form.get('next', ''), error='Wrong password.')
    store.clear_attempts('login', ip)
    session.clear()
    now = time.time()
    session.update(ok=True, dev=g.device, iat=now, last=now, csrf=pysecrets.token_hex(16))
    session.permanent = bool(g.in_app)               # the app keeps its sign-in across restarts; browsers sign out when closed
    store.touch_device(g.device)
    return redirect(safe_next(request.form.get('next', '')))


@bp.route('/logout', methods=['POST'])
@login_required
def logout():
    session.clear()
    return redirect(url_for('admin.login'))


# ------------------------------------------------------------------ inbox

def clean_view(value):
    return value if value in store.VIEWS else 'inbox'


@bp.route('', strict_slashes=False)
@login_required
def inbox():
    view = clean_view(request.args.get('view', 'inbox'))
    q = request.args.get('q', '').strip()[:100]
    try:
        pg = max(1, int(request.args.get('page', 1)))
    except ValueError:
        pg = 1
    rows, total = store.list_conversations(view, q, pg, PER_PAGE)
    return page('admin/inbox.html', **with_counts(view=view, q=q, rows=rows, total=total, pg=pg, pages=max(1, -(-total // PER_PAGE))))


def back_to_list():
    view = clean_view(request.form.get('view', 'inbox'))
    q = request.form.get('q', '').strip()[:100]
    return redirect(url_for('admin.inbox', view=view, q=q or None))


def parse_ids():
    ids = []
    for raw in request.form.getlist('ids')[:200]:
        if raw.isdigit():
            ids.append(int(raw))
    return ids


@bp.route('/bulk', methods=['POST'])
@login_required
def bulk():
    action, ids = request.form.get('action', ''), parse_ids()
    if not ids or action not in ('read', 'unread', 'archive', 'inbox', 'spam', 'delete'):
        return back_to_list()
    if action == 'delete':
        if request.form.get('confirm') != '1':
            return page('admin/confirm_delete.html', **with_counts(ids=ids, view=request.form.get('view', 'inbox'), q=request.form.get('q', ''),
                                                                   count=len(ids), back=url_for('admin.inbox')))
        store.delete_conversations(ids)
    elif action == 'read':
        store.mark_read_many(ids)
    elif action == 'unread':
        store.mark_unread(ids)
    else:
        store.set_status(ids, {'archive': 'archived', 'inbox': 'open', 'spam': 'spam'}[action])
    return back_to_list()


# ------------------------------------------------------------------ one conversation

def load_conversation(cid):
    conv = store.get_conversation(cid)
    if not conv:
        abort(404)
    return conv


def reply_subject(msgs):
    last = [m for m in msgs if m['kind'] == 'in']
    base = (last[-1]['subject'] if last else '') or 'Your message'
    return base if base.lower().startswith('re:') else 'Re: ' + base


def quoted_trail(conv, msgs):
    last = [m for m in msgs if m['kind'] == 'in']
    if not last:
        return ''
    m = last[-1]
    when = (m['created_at'] or '').replace('T', ' ').replace('Z', ' UTC') or 'an earlier date'
    return '\n\n--\nOn %s, %s wrote:\n%s' % (when, conv['name'] or conv['email'], '\n'.join('> ' + line for line in m['body'].splitlines()))


def show_conversation(cid, status=200, **ctx):
    conv = load_conversation(cid)
    store.mark_read(cid)
    msgs = store.get_messages(cid)
    ctx.setdefault('draft', '')
    ctx.setdefault('subject', reply_subject(msgs))
    return page('admin/convo.html', status, **with_counts(conv=conv, msgs=msgs, view=request.args.get('view', 'inbox'),
                                                        mail_ok=mailer.mail_configured(), **ctx))


@bp.route('/c/<int:cid>')
@login_required
def conversation(cid):
    return show_conversation(cid)


@bp.route('/c/<int:cid>/reply', methods=['POST'])
@login_required
def reply(cid):
    conv = load_conversation(cid)
    body = (request.form.get('body') or '').strip()[:10000]
    subject = mailer.one_line(request.form.get('subject'), 200)
    if not body:
        return show_conversation(cid, 400, draft=body, subject=subject, error='Write something first.')
    msgs = store.get_messages(cid)
    try:
        message_id = mailer.send_mail(conv['email'], subject or reply_subject(msgs), body + quoted_trail(conv, msgs),
                                      reply_to=formataddr(('Himanshu Joshi', mailer.reply_address(cid))), from_name='Himanshu Joshi',
                                      in_reply_to=store.last_inbound_message_id(cid), references=store.thread_message_ids(cid))
    except Exception as err:                         # keep what was typed, say why, and log it
        mailer.log_mail_error(err)
        return show_conversation(cid, 502, draft=body, subject=subject, error='The email could not be sent (%s). Your text is still here.' % type(err).__name__)
    store.add_outgoing(cid, subject or reply_subject(msgs), body, message_id)
    return redirect(url_for('admin.conversation', cid=cid) + '#end')


@bp.route('/c/<int:cid>/note', methods=['POST'])
@login_required
def note(cid):
    load_conversation(cid)
    body = (request.form.get('body') or '').strip()[:5000]
    if body:
        store.add_note(cid, body)
    return redirect(url_for('admin.conversation', cid=cid) + '#end')


@bp.route('/c/<int:cid>/star', methods=['POST'])
@login_required
def star(cid):
    conv = load_conversation(cid)
    store.set_star(cid, not conv['starred'])
    return redirect(url_for('admin.conversation', cid=cid))


@bp.route('/c/<int:cid>/status', methods=['POST'])
@login_required
def change_status(cid):
    load_conversation(cid)
    new = request.form.get('status', '')
    if new in store.STATUSES:
        store.set_status([cid], new)
    return redirect(url_for('admin.inbox'))


@bp.route('/c/<int:cid>/unread', methods=['POST'])
@login_required
def unread(cid):
    load_conversation(cid)
    store.mark_unread([cid])
    return redirect(url_for('admin.inbox'))


@bp.route('/c/<int:cid>/delete', methods=['GET', 'POST'])
@login_required
def delete(cid):
    conv = load_conversation(cid)
    if request.method == 'POST' and request.form.get('confirm') == '1':
        store.delete_conversations([cid])
        return redirect(url_for('admin.inbox'))
    return page('admin/confirm_delete.html', **with_counts(ids=[cid], view='inbox', q='', count=1, who=conv['name'] or conv['email'],
                                                           back=url_for('admin.conversation', cid=cid)))


# ------------------------------------------------------------------ mail check

@bp.route('/sync', methods=['POST'])
@login_required
def sync():
    """Look in Gmail for answers to your portal replies. The page calls this by itself; "Check mail" forces it."""
    result = mailsync.sync(force=request.form.get('force') == '1')
    status_now = mailsync.status()
    body = json.dumps({'ok': result['ok'], 'imported': result['imported'], 'skipped': result['skipped'], 'error': result['error'],
                       'unread': store.counts()['unread'], 'checked_at': status_now['checked_at']})
    return Response(body, mimetype='application/json')


@bp.route('/notify', methods=['POST'])
def notify():
    """The Android app's background check for new messages (every ~15 minutes, even while the app is closed).

    It needs a paired phone (the gate above answers 404 to anything else) but deliberately no sign-in: a background check must not keep
    your 2-hour sign-in alive. It only returns counts and the sender's name; to read a message you still sign in with your password.
    A web page cannot send the custom header below, so another site cannot make your browser call this."""
    if request.headers.get('X-Requested-With') != APP_AGENT:
        abort(404)
    mailsync.sync()                                         # rate-limited and never raises: also picks up visitors' email answers
    try:
        since = int(request.form.get('since', '-1'))
    except ValueError:
        since = -1
    resp = Response(json.dumps(store.notify_summary(since)), mimetype='application/json')
    resp.call_on_close(lambda: github_backup.sync_if_due(600))   # safety net: copy any change to GitHub that an earlier try missed
    return resp


# ------------------------------------------------------------------ export and devices

def safe_cell(value):
    """Stop spreadsheet programs from running a message that starts with = + - @ as a formula."""
    text = '' if value is None else str(value)
    return "'" + text if text[:1] in ('=', '+', '-', '@', '\t', '\r') else text


@bp.route('/export.csv')
@login_required
def export():
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['conversation', 'name', 'email', 'status', 'starred', 'kind', 'date', 'subject', 'message'])
    for r in store.export_rows():
        w.writerow([r['conversation_id'], safe_cell(r['name']), safe_cell(r['email']), r['status'], r['starred'], r['kind'],
                    r['created_at'] or '', safe_cell(r['subject']), safe_cell(r['body'])])
    return Response(out.getvalue(), mimetype='text/csv', headers={'Content-Disposition': 'attachment; filename="portfolio-messages.csv"'})


@bp.route('/devices')
@login_required
def devices():
    return page('admin/devices.html', **with_counts(view='', devices=store.list_devices(), current=g.device, mail_ok=mailer.mail_configured(), view_name='devices',
                                                    sync=mailsync.status()))


@bp.route('/devices/revoke', methods=['POST'])
@login_required
def revoke():
    target = request.form.get('id', '')
    if target == 'all':
        store.revoke_all_devices()
    elif target:
        store.revoke_device(target)
    if target == 'all' or g.device is None or not store.device_valid(g.device):
        session.clear()
        return redirect(url_for('admin.login'))
    return redirect(url_for('admin.devices'))


# The routes that edit the website (mini projects, playables, page texts, Playframe sync). They need the objects defined above.
import admin_site  # noqa: E402,F401
