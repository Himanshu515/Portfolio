"""Message storage (SQLite) and the small amount of state the admin portal needs.

There is no Flask in this file on purpose, so admin_setup.py can use it from any Python.
Everything lives in one file outside the website folder: ~/messages.db
"""
import csv
import datetime
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from contextlib import closing

DB_PATH = os.environ.get('HJ_DB', os.path.expanduser('~/messages.db'))
CSV_PATH = os.environ.get('HJ_CSV', os.path.expanduser('~/database.csv'))   # the plain backup copy; a fixed place, not 'wherever the script runs'
STATUSES = ('open', 'archived', 'spam')
VIEWS = ('inbox', 'starred', 'archived', 'spam', 'all')
PAIR_MINUTES = 15

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'archived', 'spam')),
    starred INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('in', 'out', 'note')),
    subject TEXT,
    body TEXT NOT NULL,
    created_at TEXT,
    is_read INTEGER NOT NULL DEFAULT 1,
    message_id TEXT,
    sender TEXT,
    source TEXT NOT NULL DEFAULT 'form'
);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages (conversation_id, id);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    label TEXT,
    user_agent TEXT,
    created_at TEXT,
    last_seen TEXT,
    revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pair_codes (code_hash TEXT PRIMARY KEY, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, ip TEXT, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_lookup ON attempts (kind, ts);
"""


def now():
    return datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')


def connect():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


def init():
    """Create the tables, and pull in the old database.csv messages once."""
    with closing(connect()) as db:
        db.executescript(SCHEMA)
        db.execute('BEGIN IMMEDIATE')
        _migrate(db)
        if not db.execute("SELECT 1 FROM meta WHERE key = 'csv_imported'").fetchone():
            _import_csv(db)
            db.execute("INSERT INTO meta (key, value) VALUES ('csv_imported', ?)", (now(),))
        db.commit()
    try:
        os.chmod(DB_PATH, 0o600)
    except OSError:
        pass


def _migrate(db):
    """Bring a database created by an older version up to date. Existing messages are never changed or removed."""
    cols = {r['name'] for r in db.execute('PRAGMA table_info(messages)')}
    if 'source' not in cols:
        db.execute("ALTER TABLE messages ADD COLUMN source TEXT NOT NULL DEFAULT 'form'")
        db.execute("UPDATE messages SET source = 'portal' WHERE kind = 'out'")
        db.execute("UPDATE messages SET source = 'note' WHERE kind = 'note'")
    if 'message_id' not in cols:
        db.execute('ALTER TABLE messages ADD COLUMN message_id TEXT')
    if 'sender' not in cols:
        db.execute('ALTER TABLE messages ADD COLUMN sender TEXT')
    db.execute('CREATE INDEX IF NOT EXISTS messages_by_message_id ON messages (message_id)')


def _import_csv(db):
    if not os.path.exists(CSV_PATH):
        return
    with open(CSV_PATH, newline='', encoding='utf-8', errors='replace') as f:
        for row in csv.reader(f):
            if len(row) < 4:
                continue
            name, email, subject, body = [c.strip() for c in row[:4]]
            if not email or not body:
                continue
            # these messages have no date on record, so they sort first and are marked as already read
            cur = db.execute('SELECT id FROM conversations WHERE email = ?', (email,)).fetchone()
            cid = cur['id'] if cur else db.execute(
                "INSERT INTO conversations (email, name, created_at, updated_at) VALUES (?, ?, '', '')", (email, name)).lastrowid
            db.execute("INSERT INTO messages (conversation_id, kind, subject, body, created_at, is_read) VALUES (?, 'in', ?, ?, '', 1)",
                       (cid, subject, body))


# ---------------------------------------------------------------- conversations

def add_incoming(name, email, subject, body, read=0):
    """Store a message from a visitor. Returns (conversation_id, sender_was_marked_spam). A new message reopens an archived conversation."""
    t = now()
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT id, status FROM conversations WHERE email = ?', (email,)).fetchone()
        if row:
            cid, spam = row['id'], row['status'] == 'spam'
            db.execute("UPDATE conversations SET name = ?, updated_at = ?, status = CASE WHEN status = 'archived' THEN 'open' ELSE status END WHERE id = ?", (name, t, cid))
        else:
            cid, spam = db.execute('INSERT INTO conversations (email, name, created_at, updated_at) VALUES (?, ?, ?, ?)',
                                   (email, name, t, t)).lastrowid, False
        db.execute("INSERT INTO messages (conversation_id, kind, subject, body, created_at, is_read) VALUES (?, 'in', ?, ?, ?, ?)",
                   (cid, subject, body, t, 1 if (read or spam) else 0))
        db.commit()
    return cid, spam


def add_outgoing(cid, subject, body, message_id=None):
    t = now()
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("INSERT INTO messages (conversation_id, kind, subject, body, created_at, is_read, message_id, source) VALUES (?, 'out', ?, ?, ?, 1, ?, 'portal')",
                   (cid, subject, body, t, message_id))
        db.execute('UPDATE conversations SET updated_at = ? WHERE id = ?', (t, cid))
        db.commit()


def add_note(cid, body):
    with closing(connect()) as db:
        db.execute("INSERT INTO messages (conversation_id, kind, subject, body, created_at, is_read, source) VALUES (?, 'note', '', ?, ?, 1, 'note')", (cid, body, now()))
        db.commit()


def add_imported(cid, subject, body, when, message_id, sender=''):
    """File a reply that arrived by email into its conversation. Returns False if it was already there (or the conversation is gone).
    A reply reopens an archived conversation. Replies in a spam conversation are kept quietly, as already read."""
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT status FROM conversations WHERE id = ?', (cid,)).fetchone()
        if not row or (message_id and db.execute('SELECT 1 FROM messages WHERE message_id = ?', (message_id,)).fetchone()):
            db.rollback()
            return False
        db.execute("INSERT INTO messages (conversation_id, kind, subject, body, created_at, is_read, message_id, sender, source) VALUES (?, 'in', ?, ?, ?, ?, ?, ?, 'email')",
                   (cid, subject, body, when, 1 if row['status'] == 'spam' else 0, message_id, sender))
        db.execute("UPDATE conversations SET updated_at = ?, status = CASE WHEN status = 'archived' THEN 'open' ELSE status END WHERE id = ?", (when, cid))
        db.commit()
    return True


def conversation_exists(cid):
    with closing(connect()) as db:
        return db.execute('SELECT 1 FROM conversations WHERE id = ?', (cid,)).fetchone() is not None


def has_message_id(message_id):
    if not message_id:
        return False
    with closing(connect()) as db:
        return db.execute('SELECT 1 FROM messages WHERE message_id = ?', (message_id,)).fetchone() is not None


def cid_for_message_ids(ids):
    """The conversation that one of these email ids (from a reply's In-Reply-To / References) belongs to."""
    ids = [i for i in ids if i]
    if not ids:
        return None
    with closing(connect()) as db:
        row = db.execute("SELECT conversation_id FROM messages WHERE kind = 'out' AND message_id IN (%s) ORDER BY id DESC LIMIT 1" % ','.join('?' * len(ids)), ids).fetchone()
    return row['conversation_id'] if row else None


def last_inbound_message_id(cid):
    with closing(connect()) as db:
        row = db.execute("SELECT message_id FROM messages WHERE conversation_id = ? AND kind = 'in' AND message_id IS NOT NULL ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    return row['message_id'] if row else None


def thread_message_ids(cid, limit=10):
    with closing(connect()) as db:
        rows = db.execute("SELECT message_id FROM messages WHERE conversation_id = ? AND message_id IS NOT NULL AND kind != 'note' ORDER BY id DESC LIMIT ?", (cid, limit)).fetchall()
    return [r['message_id'] for r in reversed(rows)]


def first_outgoing_at():
    with closing(connect()) as db:
        row = db.execute("SELECT MIN(created_at) AS t FROM messages WHERE kind = 'out' AND created_at != ''").fetchone()
    return row['t'] if row else None


def meta_get(key, default=None):
    with closing(connect()) as db:
        row = db.execute('SELECT value FROM meta WHERE key = ?', (key,)).fetchone()
    return row['value'] if row else default


def meta_set(key, value):
    with closing(connect()) as db:
        db.execute('INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)', (key, str(value)))
        db.commit()


def meta_setdefault(key, value):
    """Store value only if the key has none yet, and return whatever is stored. Safe if two things try at once."""
    with closing(connect()) as db:
        db.execute('INSERT OR IGNORE INTO meta (key, value) VALUES (?, ?)', (key, str(value)))
        db.commit()
        return db.execute('SELECT value FROM meta WHERE key = ?', (key,)).fetchone()['value']


def meta_delete(key):
    with closing(connect()) as db:
        db.execute('DELETE FROM meta WHERE key = ?', (key,))
        db.commit()


def try_lock(name, ttl):
    """A tiny cross-process lock (the sync must never run twice at once). Returns False if someone holds it."""
    key, t = 'lock_' + name, time.time()
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT value FROM meta WHERE key = ?', (key,)).fetchone()
        if row and t - float(row['value']) < ttl:
            db.rollback()
            return False
        db.execute('INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)', (key, str(t)))
        db.commit()
    return True


def unlock(name):
    meta_delete('lock_' + name)


def _like(q):
    return '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


_VIEW_SQL = {
    'inbox': "c.status = 'open'",
    'starred': "c.starred = 1 AND c.status != 'spam'",
    'archived': "c.status = 'archived'",
    'spam': "c.status = 'spam'",
    'all': '1 = 1',
}


def list_conversations(view='inbox', q='', page=1, per=25):
    view = view if view in _VIEW_SQL else 'inbox'
    where, params = [_VIEW_SQL[view]], []
    if q:
        where.append("(c.name LIKE ? ESCAPE '\\' OR c.email LIKE ? ESCAPE '\\' OR EXISTS "
                     "(SELECT 1 FROM messages x WHERE x.conversation_id = c.id AND (x.subject LIKE ? ESCAPE '\\' OR x.body LIKE ? ESCAPE '\\')))")
        params += [_like(q)] * 4
    where_sql = ' AND '.join(where)
    with closing(connect()) as db:
        total = db.execute('SELECT COUNT(*) FROM conversations c WHERE ' + where_sql, params).fetchone()[0]
        rows = db.execute(
            "SELECT c.*, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id AND m.kind = 'in' AND m.is_read = 0) AS unread, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id AND m.kind != 'note') AS total, "
            "lm.kind AS last_kind, lm.subject AS last_subject, lm.body AS last_body "
            "FROM conversations c LEFT JOIN messages lm ON lm.id = "
            "(SELECT id FROM messages WHERE conversation_id = c.id AND kind != 'note' ORDER BY id DESC LIMIT 1) "
            'WHERE ' + where_sql + ' ORDER BY c.updated_at DESC, c.id DESC LIMIT ? OFFSET ?',
            params + [per, max(0, page - 1) * per]).fetchall()
    return [dict(r) for r in rows], total


def counts():
    with closing(connect()) as db:
        r = db.execute("SELECT SUM(status = 'open') AS inbox, SUM(starred = 1 AND status != 'spam') AS starred, "
                       "SUM(status = 'archived') AS archived, SUM(status = 'spam') AS spam, COUNT(*) AS everything FROM conversations").fetchone()
        unread = db.execute("SELECT COUNT(*) FROM messages m JOIN conversations c ON c.id = m.conversation_id "
                            "WHERE m.kind = 'in' AND m.is_read = 0 AND c.status = 'open'").fetchone()[0]
    return {'inbox': r['inbox'] or 0, 'starred': r['starred'] or 0, 'archived': r['archived'] or 0,
            'spam': r['spam'] or 0, 'all': r['everything'] or 0, 'unread': unread}


def notify_summary(since):
    """For the phone's background check: the newest incoming message id, and which unread conversations got new messages after `since`.
    The first call (since < 0) only sets the starting point, so old messages never trigger a notification."""
    with closing(connect()) as db:
        newest = db.execute("SELECT COALESCE(MAX(id), 0) FROM messages WHERE kind = 'in'").fetchone()[0]
        if since < 0 or since > newest:                         # first run, or the inbox was restored from an older copy
            return {'newest': newest, 'count': 0, 'items': []}
        rows = db.execute("SELECT m.id AS mid, c.id AS cid, c.name AS name, c.email AS email FROM messages m JOIN conversations c ON c.id = m.conversation_id "
                          "WHERE m.kind = 'in' AND m.is_read = 0 AND c.status = 'open' AND m.id > ? ORDER BY m.id DESC", (since,)).fetchall()
    items, seen = [], {}
    for r in rows:
        if r['cid'] in seen:
            seen[r['cid']]['n'] += 1
        elif len(items) < 5:
            seen[r['cid']] = {'id': r['cid'], 'name': (r['name'] or r['email'] or '')[:60], 'n': 1}
            items.append(seen[r['cid']])
    return {'newest': newest, 'count': len(rows), 'items': items}


def get_conversation(cid):
    with closing(connect()) as db:
        row = db.execute('SELECT * FROM conversations WHERE id = ?', (cid,)).fetchone()
    return dict(row) if row else None


def get_messages(cid):
    with closing(connect()) as db:
        return [dict(r) for r in db.execute('SELECT * FROM messages WHERE conversation_id = ? ORDER BY id', (cid,)).fetchall()]


def mark_read(cid):
    with closing(connect()) as db:
        db.execute("UPDATE messages SET is_read = 1 WHERE conversation_id = ? AND kind = 'in' AND is_read = 0", (cid,))
        db.commit()


def mark_unread(ids):
    with closing(connect()) as db:
        for cid in ids:
            db.execute("UPDATE messages SET is_read = 0 WHERE id = (SELECT id FROM messages WHERE conversation_id = ? AND kind = 'in' ORDER BY id DESC LIMIT 1)", (cid,))
        db.commit()


def mark_read_many(ids):
    with closing(connect()) as db:
        for cid in ids:
            db.execute("UPDATE messages SET is_read = 1 WHERE conversation_id = ? AND kind = 'in'", (cid,))
        db.commit()


def set_status(ids, status):
    if status not in STATUSES:
        raise ValueError('bad status')
    with closing(connect()) as db:
        for cid in ids:
            db.execute('UPDATE conversations SET status = ? WHERE id = ?', (status, cid))
        if status == 'spam':                                  # nothing in spam should keep counting as new
            for cid in ids:
                db.execute("UPDATE messages SET is_read = 1 WHERE conversation_id = ? AND kind = 'in'", (cid,))
        db.commit()


def set_star(cid, value):
    with closing(connect()) as db:
        db.execute('UPDATE conversations SET starred = ? WHERE id = ?', (1 if value else 0, cid))
        db.commit()


def delete_conversations(ids):
    with closing(connect()) as db:
        n = 0
        for cid in ids:
            n += db.execute('DELETE FROM conversations WHERE id = ?', (cid,)).rowcount
        db.commit()
    return n


def export_rows():
    with closing(connect()) as db:
        return [dict(r) for r in db.execute(
            'SELECT c.id AS conversation_id, c.name, c.email, c.status, c.starred, m.kind, m.created_at, m.subject, m.body '
            'FROM messages m JOIN conversations c ON c.id = m.conversation_id ORDER BY c.id, m.id').fetchall()]


# ---------------------------------------------------------------- sign-in state

def hash_password(password, iterations=600000):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), iterations).hex()
    return 'pbkdf2_sha256$%d$%s$%s' % (iterations, salt, digest)


def check_password(password, stored):
    try:
        scheme, iterations, salt, digest = stored.split('$')
        if scheme != 'pbkdf2_sha256':
            return False
        probe = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), int(iterations)).hex()
        return hmac.compare_digest(probe, digest)
    except (ValueError, AttributeError):
        return False


def add_attempt(kind, ip):
    with closing(connect()) as db:
        db.execute('INSERT INTO attempts (kind, ip, ts) VALUES (?, ?, ?)', (kind, ip, time.time()))
        db.execute('DELETE FROM attempts WHERE ts < ?', (time.time() - 86400,))
        db.commit()


def count_attempts(kind, ip=None, window=900):
    with closing(connect()) as db:
        if ip is None:
            return db.execute('SELECT COUNT(*) FROM attempts WHERE kind = ? AND ts > ?', (kind, time.time() - window)).fetchone()[0]
        return db.execute('SELECT COUNT(*) FROM attempts WHERE kind = ? AND ip = ? AND ts > ?', (kind, ip, time.time() - window)).fetchone()[0]


def clear_attempts(kind, ip):
    with closing(connect()) as db:
        db.execute('DELETE FROM attempts WHERE kind = ? AND ip = ?', (kind, ip))
        db.commit()


def create_device(label, user_agent=''):
    did = secrets.token_hex(16)
    t = now()
    with closing(connect()) as db:
        db.execute('INSERT INTO devices (id, label, user_agent, created_at, last_seen) VALUES (?, ?, ?, ?, ?)', (did, label[:40], user_agent[:160], t, t))
        db.commit()
    return did


def device_valid(did):
    if not did:
        return False
    with closing(connect()) as db:
        return db.execute('SELECT 1 FROM devices WHERE id = ? AND revoked = 0', (did,)).fetchone() is not None


def touch_device(did):
    with closing(connect()) as db:
        db.execute('UPDATE devices SET last_seen = ? WHERE id = ?', (now(), did))
        db.commit()


def list_devices():
    with closing(connect()) as db:
        return [dict(r) for r in db.execute('SELECT * FROM devices ORDER BY revoked, created_at DESC').fetchall()]


def revoke_device(did_or_prefix):
    with closing(connect()) as db:
        n = db.execute('UPDATE devices SET revoked = 1 WHERE revoked = 0 AND id LIKE ?', (did_or_prefix.replace('%', '').replace('_', '') + '%',)).rowcount
        db.commit()
    return n


def revoke_all_devices():
    with closing(connect()) as db:
        n = db.execute('UPDATE devices SET revoked = 1 WHERE revoked = 0').rowcount
        db.commit()
    return n


_CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'          # no 0/O or 1/I to mix up


def _code_hash(secret, code):
    return hmac.new(secret.encode('utf-8'), code.encode('utf-8'), hashlib.sha256).hexdigest()


def normalize_code(code):
    return ''.join(ch for ch in str(code).upper() if ch.isalnum())


def create_pair_code(secret):
    """One active code at a time. Valid for PAIR_MINUTES and for a single use."""
    code = ''.join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
    with closing(connect()) as db:
        db.execute('DELETE FROM pair_codes')
        db.execute('INSERT INTO pair_codes (code_hash, expires_at) VALUES (?, ?)', (_code_hash(secret, code), time.time() + PAIR_MINUTES * 60))
        db.commit()
    return code[:4] + '-' + code[4:]


def consume_pair_code(secret, code):
    code = normalize_code(code)
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM pair_codes WHERE expires_at < ?', (time.time(),))
        row = db.execute('SELECT 1 FROM pair_codes WHERE code_hash = ?', (_code_hash(secret, code),)).fetchone() if len(code) == 8 else None
        if row:
            db.execute('DELETE FROM pair_codes')
        db.commit()
    return row is not None
