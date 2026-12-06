"""Bring replies from Gmail into the portal, so a whole conversation lives in one place (and the emails stay in Gmail too).

What gets imported: ONLY emails that are answers to something you sent from the portal. An email counts as an answer if
  1. its In-Reply-To / References headers point at an email the portal sent, or
  2. it was sent to the secret tagged address the portal put in Reply-To (you+hjc<id><code>@gmail.com).
Everything else in your Gmail is never looked at beyond its headers, and never imported.

Gmail is opened read-only and messages are fetched with PEEK, so nothing is marked as read, moved or deleted.
No Flask in this file, so sync_mail.py can run it from the PythonAnywhere console or as a scheduled task.
"""
import email
import imaplib
import re
import time
from datetime import datetime, timedelta, timezone
from email import policy
from email.utils import formataddr, getaddresses, parseaddr, parsedate_to_datetime
from html.parser import HTMLParser

import mailer
import store

MIN_INTERVAL = 45            # seconds between automatic checks
FAIL_BACKOFF = 300           # after a failure wait 5 minutes before trying again by itself (a stuck connection must never slow the site)
MAX_EXAMINE = 200            # headers looked at per check; the rest are picked up next time
MAX_BODY = 20000
IMAP_TIMEOUT = 8
HEADER_FIELDS = 'FROM TO CC DELIVERED-TO X-ORIGINAL-TO MESSAGE-ID IN-REPLY-TO REFERENCES'
MSGID_RE = re.compile(r'<[^<>\s]+>')
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


# ------------------------------------------------------------------ reading the text of an email

class _TextExtractor(HTMLParser):
    BLOCKS = {'p', 'div', 'br', 'tr', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'table', 'ul', 'ol'}
    VOID = {'br', 'img', 'hr', 'input', 'meta', 'link', 'area', 'base', 'col', 'wbr'}

    def __init__(self, skip_quotes=True):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip, self.skip_quotes = [], 0, skip_quotes

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get('class') or ''
        hidden = tag in ('script', 'style', 'head', 'title') or (self.skip_quotes and (tag == 'blockquote' or 'gmail_quote' in cls or 'yahoo_quoted' in cls))
        if self.skip or hidden:
            if tag not in self.VOID:
                self.skip += 1
            return
        if tag in self.BLOCKS:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if self.skip:
            self.skip -= 1
        elif tag in self.BLOCKS:
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(markup):
    for skip_quotes in (True, False):                       # second pass keeps everything, in case the markup was malformed and the first pass lost it all
        parser = _TextExtractor(skip_quotes)
        try:
            parser.feed(markup)
            parser.close()
        except Exception:
            pass
        text = re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t\xa0]+', ' ', ''.join(parser.parts))).strip()
        if text:
            return text
    return ''


_WROTE = re.compile(r'^\s*On\s.{3,300}?\bwrote:\s*$', re.I)
_ORIGINAL = re.compile(r'^\s*-{2,}\s*(Original Message|Forwarded message)\s*-{2,}\s*$', re.I)
_RULE = re.compile(r'^\s*_{10,}\s*$')
_FROM = re.compile(r'^\s*(From|De|Von|Da):\s+\S', re.I)
_OTHER_HEADERS = re.compile(r'^\s*(Sent|Date|To|Subject):', re.I)


def strip_quoted(text):
    """Drop the quoted copy of earlier messages that mail programs add under a reply, so the thread shows only what the person wrote."""
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    cut = len(lines)
    for i, line in enumerate(lines):
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ''
        wrapped = line.lstrip().startswith('On ') and not line.rstrip().endswith('wrote:') and _WROTE.match(line.rstrip() + ' ' + nxt)
        if _WROTE.match(line) or wrapped or _ORIGINAL.match(line):
            cut = i
            break
        if _RULE.match(line) and i + 1 < len(lines) and _FROM.match(lines[i + 1]):
            cut = i
            break
        if _FROM.match(line) and i > 0 and not lines[i - 1].strip() and any(_OTHER_HEADERS.match(x) for x in lines[i + 1:i + 5]):
            cut = i
            break
        if line.startswith('>') and all(x.startswith('>') or not x.strip() for x in lines[i:]):
            cut = i
            break
    kept = lines[:cut]
    while kept and (not kept[-1].strip() or kept[-1].startswith('>')):
        kept.pop()
    return '\n'.join(kept).strip()


def extract_text(msg):
    attachments = 0
    try:
        attachments = len(list(msg.iter_attachments()))
    except Exception:
        pass
    part = msg.get_body(preferencelist=('plain', 'html'))
    text = ''
    if part is not None:
        try:
            content = part.get_content()
        except (LookupError, UnicodeError):
            content = (part.get_payload(decode=True) or b'').decode('utf-8', 'replace')
        text = html_to_text(content) if part.get_content_type() == 'text/html' else content
    result = strip_quoted(text) or text.strip() or '(empty message)'
    if len(result) > MAX_BODY:
        result = result[:MAX_BODY] + '\n\n[Shortened. Open the email in Gmail to read all of it.]'
    if attachments:
        result += '\n\n[%d attachment%s not imported. Open the email in Gmail to see %s.]' % (attachments, '' if attachments == 1 else 's', 'it' if attachments == 1 else 'them')
    return result


def message_time(msg):
    """When the person sent it, as UTC text. Falls back to now if the date is missing or silly."""
    now = datetime.now(timezone.utc)
    try:
        when = parsedate_to_datetime(str(msg.get('Date', '')))
        when = when.astimezone(timezone.utc) if when.tzinfo else when.replace(tzinfo=timezone.utc)
        if when > now + timedelta(hours=1) or when.year < 2000:
            when = now
    except Exception:
        when = now
    return when.strftime('%Y-%m-%dT%H:%M:%SZ')


# ------------------------------------------------------------------ deciding whether an email is an answer

def match_conversation(hdr, user):
    """The conversation this email answers, or None. None means: leave it alone."""
    try:
        from_addr = parseaddr(str(hdr.get('From', '')))[1].lower()
        if from_addr == user.lower():
            return None                                      # our own mail (for example when you test with your own address)
        mid = str(hdr.get('Message-ID', '')).strip()
        if mid and store.has_message_id(mid):
            return None                                      # already in the portal
        refs = MSGID_RE.findall(str(hdr.get('In-Reply-To', '')) + ' ' + str(hdr.get('References', '')))
        cid = store.cid_for_message_ids(refs)
        if cid:
            return cid
        for field in ('To', 'Cc', 'Delivered-To', 'X-Original-To'):
            for _, addr in getaddresses([str(v) for v in (hdr.get_all(field) or [])]):
                cid = mailer.cid_from_reply_address(addr, user)
                if cid and store.conversation_exists(cid):
                    return cid
    except Exception as err:
        mailer.log_mail_error(err)
    return None


# ------------------------------------------------------------------ talking to Gmail

def _connect(cfg):
    host, port = cfg.get('imap_host', 'imap.gmail.com'), int(cfg.get('imap_port', 993))
    client = (imaplib.IMAP4_SSL if cfg.get('imap_ssl', True) else imaplib.IMAP4)(host, port, timeout=IMAP_TIMEOUT)
    try:
        client.login(cfg['user'], cfg.get('app_password', '').replace(' ', ''))
    except Exception:
        _close(client)
        raise
    return client


def _close(client):
    try:
        client.logout()
    except Exception:
        pass


def _select(client):
    """Open the inbox READ-ONLY (so nothing can be marked as read) and return its UIDVALIDITY."""
    typ, data = client.select('INBOX', readonly=True)
    if typ != 'OK':
        raise RuntimeError('could not open the Gmail inbox')
    typ, vals = client.response('UIDVALIDITY')
    return int(vals[0]) if vals and vals[0] else 0, (data[0] if data else b'0')


def _search(client, *criteria):
    typ, data = client.uid('SEARCH', None, *criteria)
    return sorted(int(x) for x in (data[0].split() if data and data[0] else []))


def _fetch_headers(client, uids):
    found = {}
    for i in range(0, len(uids), 50):
        chunk = uids[i:i + 50]
        typ, data = client.uid('FETCH', ','.join(str(u) for u in chunk), '(UID BODY.PEEK[HEADER.FIELDS (%s)])' % HEADER_FIELDS)
        for item in data or []:
            if isinstance(item, tuple):
                m = re.search(rb'UID (\d+)', item[0])
                if m:
                    found[int(m.group(1))] = email.message_from_bytes(item[1], policy=policy.default)
    return found


def _fetch_full(client, uid):
    typ, data = client.uid('FETCH', str(uid), '(BODY.PEEK[])')
    for item in data or []:
        if isinstance(item, tuple):
            return item[1]
    return b''


def _process(client, uids, user):
    """Look at the headers of these emails; fetch and import only the ones that answer a portal reply."""
    imported = 0
    headers = _fetch_headers(client, uids)
    for uid in uids:
        hdr = headers.get(uid)
        cid = match_conversation(hdr, user) if hdr is not None else None
        if not cid:
            continue
        msg = email.message_from_bytes(_fetch_full(client, uid), policy=policy.default)
        conv = store.get_conversation(cid)
        from_name, from_addr = parseaddr(str(msg.get('From', '')))
        sender = '' if not conv or from_addr.lower() == conv['email'].lower() else formataddr((mailer.one_line(from_name, 60), from_addr))
        if store.add_imported(cid, mailer.one_line(msg.get('Subject', ''), 200), extract_text(msg), message_time(msg),
                              str(msg.get('Message-ID', '')).strip() or None, sender):
            imported += 1
    return imported


def _run(cfg):
    client = _connect(cfg)
    try:
        uidvalidity, _ = _select(client)
        user = cfg['user']
        last, saved = store.meta_get('imap_last_uid'), store.meta_get('imap_uidvalidity')
        if last is None or saved != str(uidvalidity):
            # First check ever (or Gmail renumbered the inbox). Never go through the whole mailbox: start from "now".
            # The one exception: if replies were already sent from the portal, look back to the day of the first one.
            everything = _search(client, 'ALL')
            todo = []
            first_out = store.first_outgoing_at() if last is None else None
            if first_out:
                day = datetime.strptime(first_out, '%Y-%m-%dT%H:%M:%SZ') - timedelta(days=1)
                todo = _search(client, 'SINCE', '%02d-%s-%d' % (day.day, MONTHS[day.month - 1], day.year))[-500:]
            imported = _process(client, todo, user)
            store.meta_set('imap_uidvalidity', uidvalidity)
            store.meta_set('imap_last_uid', max(everything) if everything else 0)
            return imported
        last = int(last)
        todo = [u for u in _search(client, 'UID', '%d:*' % (last + 1)) if u > last][:MAX_EXAMINE]    # "n:*" always returns the newest message, so filter
        imported = _process(client, todo, user)
        if todo:
            store.meta_set('imap_last_uid', max(todo))
        return imported
    finally:
        _close(client)


def friendly(err):
    text = str(err)
    if isinstance(err, imaplib.IMAP4.error):
        if 'AUTHENTICATIONFAILED' in text.upper() or 'invalid credentials' in text.lower() or 'application-specific' in text.lower():
            return 'Gmail refused the login. Check the app password in ~/mail_secrets.json.'
        return 'Gmail said no: ' + text[:120]
    if isinstance(err, (OSError, TimeoutError)):
        return 'Could not reach Gmail (%s).' % type(err).__name__
    if isinstance(err, RuntimeError):
        return text[:160]
    return '%s: %s' % (type(err).__name__, text[:120])


def sync(force=False):
    """Check Gmail now. Safe to call as often as you like: automatic calls are rate-limited, and it never raises."""
    t = time.time()
    res = {'ok': True, 'imported': 0, 'skipped': False, 'error': ''}
    try:
        if not force:
            if t - float(store.meta_get('sync_at', '0') or 0) < MIN_INTERVAL:
                res['skipped'] = True
                res['error'] = store.meta_get('sync_error', '') or ''
                res['ok'] = not res['error']
                return res
            if t < float(store.meta_get('sync_backoff', '0') or 0):
                res.update(skipped=True, ok=False, error=store.meta_get('sync_error', '') or 'Waiting a few minutes before trying Gmail again.')
                return res
        if not store.try_lock('sync', 90):
            res['skipped'] = True
            return res
        try:
            res['imported'] = _run(mailer.load_mail_settings())
            store.meta_set('sync_ok_at', time.time())
            store.meta_delete('sync_error')
            store.meta_delete('sync_backoff')
        except Exception as err:
            res.update(ok=False, error=friendly(err))
            store.meta_set('sync_error', res['error'])
            store.meta_set('sync_backoff', time.time() + FAIL_BACKOFF)
            mailer.log_mail_error(err)
        finally:
            store.meta_set('sync_at', time.time())
            store.unlock('sync')
    except Exception as err:                                # even the database being busy must not break a page
        mailer.log_mail_error(err)
        res.update(ok=False, error=friendly(err))
    return res


def status():
    def iso(key):
        v = store.meta_get(key)
        return datetime.fromtimestamp(float(v), timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if v else ''
    return {'checked_at': iso('sync_at'), 'ok_at': iso('sync_ok_at'), 'error': store.meta_get('sync_error', '') or ''}


def selftest():
    """Log in read-only and report how many emails the inbox holds. Reads no content; used to confirm the Gmail login works."""
    cfg = mailer.load_mail_settings()
    client = _connect(cfg)
    try:
        _, exists = _select(client)
        return 'Gmail inbox login OK. The inbox holds %s emails.' % exists.decode() if isinstance(exists, bytes) else str(exists)
    finally:
        _close(client)
