"""Sending email through Gmail. The login is read from ~/mail_secrets.json (see README.md), never kept in the code.

No Flask in this file on purpose, so send_test_mail.py works from any Python.
"""
import hashlib
import hmac
import json
import os
import re
import secrets as pysecrets
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

import store

MAIL_TO = 'coderboyhimanshu@gmail.com'                     # where contact-form messages are delivered
SECRETS_PATH = os.environ.get('HJ_MAIL_SECRETS', os.path.expanduser('~/mail_secrets.json'))
MAIL_LOG = os.environ.get('HJ_MAIL_LOG', os.path.expanduser('~/mail_errors.log'))


def one_line(text, limit=200):
    """Collapse newlines and tabs so a value can never smuggle extra email headers."""
    return ' '.join(str(text or '').split())[:limit]


def log_mail_error(err):
    try:
        with open(MAIL_LOG, 'a', encoding='utf-8') as f:
            f.write('%s  %s: %s\n' % (datetime.now().isoformat(timespec='seconds'), type(err).__name__, err))
    except OSError:
        pass


def load_mail_settings():
    try:
        with open(SECRETS_PATH, encoding='utf-8') as f:
            cfg = json.load(f)
    except FileNotFoundError:
        raise RuntimeError('mail is not set up yet: create %s' % SECRETS_PATH)
    if not cfg.get('user'):
        raise RuntimeError('%s needs a "user"' % SECRETS_PATH)
    return cfg


def mail_configured():
    try:
        load_mail_settings()
        return True
    except Exception:
        return False


REPLY_TAG = 'hjc'                                          # replies to the portal come back to  you+hjc<conversation id>@gmail.com


def mailbox_user():
    """The Gmail address the portal sends from and reads replies from."""
    return load_mail_settings()['user']


def _tag_code(cid):
    """A short secret code for this conversation, so nobody can file a fake reply by guessing an address."""
    key = store.meta_setdefault('reply_tag_key', pysecrets.token_hex(16))
    return hmac.new(key.encode('utf-8'), ('conversation:%d' % int(cid)).encode('utf-8'), hashlib.sha256).hexdigest()[:8]


def reply_address(cid):
    """A tagged version of your own address, like  you+hjc12ab34cd56@gmail.com . Gmail delivers it to your normal inbox,
    and the tag tells the portal which conversation a reply belongs to."""
    local, _, domain = mailbox_user().partition('@')
    return '%s+%s%d%s@%s' % (local.split('+')[0], REPLY_TAG, int(cid), _tag_code(cid), domain)


def cid_from_reply_address(addr, user):
    """The conversation a tagged address belongs to, or None if it is not one of ours (or the secret code is wrong)."""
    local, _, domain = user.lower().partition('@')
    m = re.match(r'^%s\+%s(\d+)([0-9a-f]{8})@%s$' % (re.escape(local.split('+')[0]), REPLY_TAG, re.escape(domain)), addr.strip().lower())
    if not m:
        return None
    cid = int(m.group(1))
    return cid if hmac.compare_digest(m.group(2), _tag_code(cid)) else None


def send_mail(to, subject, body, reply_to=None, from_name='Portfolio', in_reply_to=None, references=None):
    """Send one plain-text email and return its Message-ID. Raises on any problem; callers decide what the visitor sees."""
    cfg = load_mail_settings()
    user, password = cfg['user'], cfg.get('app_password', '').replace(' ', '')
    msg = EmailMessage()
    msg['From'] = formataddr((one_line(from_name, 80), user))
    msg['To'] = one_line(to, 200)
    if reply_to:
        msg['Reply-To'] = one_line(reply_to, 300)
    msg['Subject'] = one_line(subject, 250)
    msg['Date'] = formatdate(localtime=True)
    message_id = make_msgid(domain='himanshu515.pythonanywhere.com')
    msg['Message-ID'] = message_id
    if in_reply_to:
        msg['In-Reply-To'] = one_line(in_reply_to, 300)
    if references:
        msg['References'] = one_line(' '.join(references), 1000)
    msg.set_content(body)
    with smtplib.SMTP(cfg.get('host', 'smtp.gmail.com'), int(cfg.get('port', 587)), timeout=8) as smtp:
        if cfg.get('starttls', True):
            smtp.starttls(context=ssl.create_default_context())
        if password:
            smtp.login(user, password)
        smtp.send_message(msg)
    return message_id
