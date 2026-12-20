from flask import Flask, render_template, url_for, request, redirect, abort, send_from_directory, send_file
from jinja2 import TemplateNotFound
from datetime import datetime
import csv
import json
import os
import re
import time

import admin as admin_portal
import content
import store
from mailer import MAIL_TO, log_mail_error, one_line, send_mail

app = Flask(__name__)

# Pages that are part of the new site shell, never served by the generic route below.
PARTIALS = {'layout.html'}

def render_project(slug):
    v = content.view()
    p = dict(v['details'][slug])
    order = v['order'][p['section']]
    link = p['link']
    p['cover'] = v['covers'].get(link)
    i = order.index(link) if link in order else -1
    nb = lambda j: {'link': order[j], 'title': v['titles'][order[j]]} if 0 <= j < len(order) else None
    return render_template('project.html', p=p, prev=nb(i - 1) if i >= 0 else None, next=nb(i + 1) if i >= 0 else None)


@app.context_processor
def shared():
    v = content.view()
    return {'year': datetime.now().year, 'works': v['works'], 'apps': v['apps'], 'playables': v['playables'], 'cats': v['cats'],
            't': content.text, 'rich': content.rich, 'br': content.br, 'lines': content.lines, 'skills': content.skills, 'phone_href': content.phone_href}


@app.route('/')
@app.route('/index.html')
def home():
    return render_template('index.html')


@app.route('/works')
@app.route('/works.html')
def works():
    return render_template('works.html')


@app.route('/playables')
@app.route('/playables.html')
def playables():
    return render_template('playables.html')


# A playable runs in a sandbox: it can play, but it cannot touch this site's cookies or pages, even when opened on its own.
PLAY_CSP = "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox allow-modals allow-pointer-lock allow-forms; frame-ancestors 'self'"


@app.route('/play/<slug>')
def play(slug):
    shown = next((p for p in content.view()['playables'] if p['slug'] == slug), None)
    path = content.playable_file(slug) if shown else None
    if not path:
        abort(404)
    resp = send_file(path, mimetype='text/html', conditional=True, max_age=300)
    resp.headers['Content-Security-Policy'] = PLAY_CSP
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


@app.route('/demo/<slug>')
def demo(slug):
    item = content.get_item(slug)
    path = os.path.join(content.demo_dir(), item['play_file'] + '.html') if item and not item['hidden'] and item['play_file'] else None
    if not path or not os.path.isfile(path):
        abort(404)
    resp = send_file(path, mimetype='text/html', conditional=True, max_age=300)
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


@app.route('/apps')
@app.route('/apps.html')
def apps():
    return render_template('apps.html')


@app.route('/about')
@app.route('/about.html')
def about():
    return render_template('about.html')


@app.route('/contact')
@app.route('/contact.html')
def contact():
    return render_template('contact.html')


@app.route('/favicon.ico')
def favicon():
    # Browsers ask for /favicon.ico on their own, so serve the new icon from the root too.
    return send_from_directory(os.path.join(app.root_path, 'static', 'assets'), 'favicon.ico')


@app.route('/submit_form.html')
@app.route('/payment.html')
def thanks():
    return render_template('thanks.html')


@app.route('/<string:page_name>')
def html_page(page_name):
    slug = page_name[:-5] if page_name.endswith('.html') else page_name
    if slug in content.view()['details']:
        return render_project(slug)
    if page_name in PARTIALS or page_name in ('project.html', 'thanks.html'):
        abort(404)
    try:
        return render_template(page_name)
    except TemplateNotFound:
        abort(404)


# ---------------------------------------------------------------------------
# Contact form: every message is saved (database.csv + the admin inbox) and emailed to MAIL_TO.
# The mail login lives in ~/mail_secrets.json, see mailer.py and README.md.
# ---------------------------------------------------------------------------
EMAIL_RE = re.compile(r'^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$')
RATE_LIMIT, RATE_WINDOW = 5, 3600          # at most 5 messages per visitor per hour
_hits = {}


def send_contact_email(data, cid=None):
    """The heads-up email. There is deliberately no Reply-To: you answer from the portal, so the whole conversation stays in one place."""
    link = 'https://himanshu515.pythonanywhere.com/admin' + ('/c/%d' % cid if cid else '')
    send_mail(
        MAIL_TO,
        '[Portfolio] ' + (data['subject'] or 'New message from ' + data['name']),
        'You got a new message from your portfolio "Let\'s talk" form.\n\n'
        'Name:    %s\nEmail:   %s\nSubject: %s\n\n%s\n\n'
        '-- Read and reply in your portal: %s\n'
        % (data['name'], data['email'], data['subject'] or '(none)', data['message'], link),
        from_name='Portfolio contact form')


def write_to_csv(data):
    with open(store.CSV_PATH, mode='a', newline='', encoding='utf-8') as database2:
        csv_writer = csv.writer(database2, delimiter=',', quotechar='"', quoting=csv.QUOTE_MINIMAL)
        csv_writer.writerow([data['name'], data['email'], data['subject'], data['message']])


def too_many(ip):
    now = time.time()
    recent = [t for t in _hits.get(ip, []) if now - t < RATE_WINDOW]
    recent.append(now)
    _hits[ip] = recent
    return len(recent) > RATE_LIMIT


@app.route('/submit_form', methods=['POST', 'GET'])
def submit_form():
    if request.method != 'POST':
        return redirect(url_for('contact'))
    form = request.form
    if form.get('website'):                                   # hidden trap field: only bots fill it in
        return redirect('/submit_form.html')
    data = {
        'name': one_line(form.get('name'), 100),
        'email': one_line(form.get('email'), 150),
        'subject': one_line(form.get('subject'), 150),
        'message': (form.get('message') or '').strip()[:5000],
    }
    if not data['name'] or not data['message'] or not EMAIL_RE.match(data['email']):
        return redirect(url_for('contact') + '?error=1#form')
    ip = (request.headers.get('X-Forwarded-For') or request.remote_addr or '').split(',')[0].strip()
    if too_many(ip):
        return redirect(url_for('contact') + '?error=2#form')
    try:
        write_to_csv(data)                                    # always keep a copy, even if everything else fails
    except OSError as err:
        log_mail_error(err)
    notify, cid = True, None
    try:
        cid, from_spam_sender = store.add_incoming(data['name'], data['email'], data['subject'], data['message'])
        notify = not from_spam_sender                         # senders you marked as spam are stored quietly, with no email
    except Exception as err:
        log_mail_error(err)
    if notify:
        try:
            send_contact_email(data, cid)
        except Exception as err:                              # the visitor still sees "thank you"; the reason goes to the log
            log_mail_error(err)
    return redirect('/submit_form.html')


# ---------------------------------------------------------------------------
# Admin portal (private inbox). Invisible unless ~/admin_secrets.json exists AND the browser has been paired.
# ---------------------------------------------------------------------------
try:
    store.init()
except Exception as err:                                      # the public site must keep working even if the inbox cannot start
    log_mail_error(err)
admin_portal.configure(app)
app.register_blueprint(admin_portal.bp)
