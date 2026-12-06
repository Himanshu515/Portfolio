"""Keeps the Playables page in step with the Playframe Interactive showcase.

Playframe's showcase page (https://playframeinteractive.vercel.app/work) shows each playable in an <iframe src="/demos/<name>.html">.
This module reads that list, copies every playable into this site, and keeps the copies up to date. Playables that are removed from
Playframe are hidden here (never deleted); playables you added yourself are never touched.

Who does the fetching: a free PythonAnywhere account may only visit a short list of websites, and Playframe's address is not on it,
so the Android app does the fetching and hands the playables over (plan / push / done below, used by the app).
The server can also do it itself (pull) when its account has open internet access.
Everything that is copied is shown in a sandbox (see /play/<slug> in server.py), so a copied page can never touch this site.
"""
import hashlib
import json
import os
import re
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import content
import store

DEFAULT_URL = 'https://playframeinteractive.vercel.app'
DEFAULT_PAGE = '/work'
TITLE_SUFFIX = re.compile(r'\s*(interactive\s+)?(portrait\s+)?(playable\s+)?(live\s+)?preview\s*$', re.I)
LISTING_MAX = 2 * 1024 * 1024
MAX_ITEMS = 60

# Playframe renamed some demos. The older copy on this site is hidden (not deleted) once the new one has arrived.
LEGACY_REPLACED = {'block-clear': 'clear-the-cubes', 'block-n-grid': 'grid-builder', 'magic-sort': 'color-cascade', 'merge-block': 'merge-momentum'}


# ------------------------------------------------------------------ settings and status

def allow_http():
    return os.environ.get('HJ_PF_ALLOW_HTTP') == '1'                # only the tests use a plain-http fake Playframe


def settings():
    return {'url': store.meta_get('pf_url') or DEFAULT_URL, 'page': store.meta_get('pf_page') or DEFAULT_PAGE, 'auto': store.meta_get('pf_auto', '1') == '1'}


def save_settings(url, auto, page=None):
    url = (url or '').strip().rstrip('/')
    pattern = r'^https://[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+(:\d{2,5})?$' if not allow_http() else r'^https?://[A-Za-z0-9.-]+(:\d{2,5})?$'
    if not re.match(pattern, url) or re.match(r'^https?://[\d.]+(:\d+)?$', url) and not allow_http():
        raise content.ContentError('Please type the Playframe website address like https://playframeinteractive.vercel.app (no page name).')
    page = (page or DEFAULT_PAGE).strip() or DEFAULT_PAGE
    if not re.match(r'^/[A-Za-z0-9/_.-]{0,100}$', page):
        raise content.ContentError('The page that lists the playables must look like /work')
    store.meta_set('pf_url', url)
    store.meta_set('pf_page', page)
    store.meta_set('pf_auto', '1' if auto else '0')


def status():
    try:
        s = json.loads(store.meta_get('pf_status') or '{}')
    except ValueError:
        s = {}
    return s


def _set_status(**kw):
    kw['at'] = time.time()
    store.meta_set('pf_status', json.dumps(kw))


# ------------------------------------------------------------------ reading Playframe's page

class _Frames(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.frames = []

    def handle_starttag(self, tag, attrs):
        if tag == 'iframe':
            a = dict(attrs)
            if a.get('src'):
                self.frames.append((a.get('title') or '', a['src']))


def parse_listing(page_html, page_url):
    """The playables listed on Playframe's showcase page: [{'slug', 'title', 'src'}]. Only pages on the same website count."""
    p = _Frames()
    p.feed(page_html)
    base = urlparse(page_url)
    out, seen = [], set()
    for title, src in p.frames:
        full = urljoin(page_url, src)
        u = urlparse(full)
        if u.scheme != base.scheme or u.netloc != base.netloc:
            continue
        m = re.match(r'^/(?:[A-Za-z0-9._/-]*/)?([A-Za-z0-9][A-Za-z0-9-]{0,58})\.html$', u.path)
        if not m:
            continue
        slug = m.group(1).lower()
        if slug in seen or not content.SLUG_RE.match(slug):
            continue
        seen.add(slug)
        name = TITLE_SUFFIX.sub('', title).strip() or slug.replace('-', ' ').title()
        out.append({'slug': slug, 'title': name[:100], 'src': u.scheme + '://' + u.netloc + u.path})
        if len(out) >= MAX_ITEMS:
            break
    return out


# ------------------------------------------------------------------ taking a playable in

def known():
    """What this site already has from Playframe, so the app can skip what has not changed: {slug: etag}."""
    return {p['slug']: p['etag'] for p in content.all_playables() if p['source'] == 'playframe' and p['etag']}


def ingest(slug, title, body, etag=''):
    """Store one playable from Playframe. Returns 'new', 'updated' or 'same'. Raises ContentError for anything that is not a good page."""
    slug = (slug or '').strip().lower()
    if not re.match(r'^[a-z0-9][a-z0-9-]{0,58}$', slug):
        raise content.ContentError('Not a valid playable name.')
    title = (title or '').strip()[:100] or slug.replace('-', ' ').title()
    content.check_html(body)
    sha = hashlib.sha256(body).hexdigest()
    existing = content.get_playable(slug)
    if existing and existing['source'] != 'playframe' and not existing['legacy']:
        slug = 'pf-' + slug                                          # never overwrite a playable you added yourself
        existing = content.get_playable(slug)
    path = os.path.join(content.play_dir(), slug + '.html')
    if existing is None or existing['sha'] != sha or not os.path.isfile(path):
        content.write_atomic(path, body)
    result = {'r': 'same'}

    def apply(ps):
        p = next((x for x in ps if x['slug'] == slug), None)
        if p is None:
            ps.append({'slug': slug, 'title': title, 'source': 'playframe', 'legacy': False, 'hidden': False, 'gone': False, 'title_locked': False,
                       'etag': etag, 'sha': sha, 'note': '', 'added': time.time()})
            result['r'] = 'new'
        else:
            if p['sha'] != sha or p['source'] != 'playframe' or p['gone']:
                result['r'] = 'updated'
            if p['source'] != 'playframe':
                p['source'], p['legacy'] = 'playframe', False        # a copy of a Playframe playable that was already on the site
            if not p['title_locked']:
                p['title'] = title
            p['etag'], p['sha'], p['gone'] = etag, sha, False
        for old, new in LEGACY_REPLACED.items():                     # an older copy of a renamed playable steps aside
            if new == slug:
                o = next((x for x in ps if x['slug'] == old), None)
                if o and o['legacy'] and o['source'] == 'manual' and not o['hidden'] and not o['note']:
                    o['hidden'], o['note'] = True, 'Older version of "%s" (hidden by the Playframe sync)' % title
    content.update_playables(apply)
    _note_run(result['r'], title)
    return result['r']


def _note_run(kind, title):
    if kind == 'same':
        return
    try:
        run = json.loads(store.meta_get('pf_run') or '{}')
    except ValueError:
        run = {}
    run.setdefault(kind, []).append(title)
    store.meta_set('pf_run', json.dumps(run))


def finish(seen, via, error=''):
    """The sync is complete: `seen` is every playable slug that Playframe lists right now. Playables it no longer lists are hidden here."""
    seen = {s for s in seen if content.SLUG_RE.match(s)}
    gone = []
    if seen:
        def apply(ps):
            for p in ps:
                if p['source'] != 'playframe':
                    continue
                if p['slug'] in seen:
                    p['gone'] = False                                # it is (back) on Playframe
                elif not p['gone']:
                    p['gone'] = True
                    gone.append(p['title'])
        content.update_playables(apply)
    try:
        run = json.loads(store.meta_get('pf_run') or '{}')
    except ValueError:
        run = {}
    store.meta_delete('pf_run')
    _set_status(via=via, ok=not error, error=error, seen=len(seen), new=run.get('new', []), updated=run.get('updated', []), gone=gone)


# ------------------------------------------------------------------ the server doing it itself (needs open internet access)

def _fetch(url, limit, etag=''):
    import urllib.error
    import urllib.request

    class SameHost(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            a, b = urlparse(req.full_url), urlparse(newurl)
            if (a.scheme, a.netloc) != (b.scheme, b.netloc):
                raise urllib.error.HTTPError(newurl, 403, 'redirect to another site refused', headers, fp)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    req = urllib.request.Request(url, headers={'User-Agent': 'HJPortfolioSync/1.0', 'Accept': 'text/html'})
    if etag:
        req.add_header('If-None-Match', etag)
    opener = urllib.request.build_opener(SameHost)
    try:
        with opener.open(req, timeout=20) as r:
            body = r.read(limit + 1)
            if len(body) > limit:
                raise content.ContentError('A page from Playframe was too big.')
            return r.status, body, r.headers.get('ETag', '')
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, b'', etag
        raise


def friendly(err):
    text = str(err)
    if isinstance(err, content.ContentError):
        return text
    if '403' in text or 'Forbidden' in text or 'Tunnel' in text:
        return ('This server is on a free PythonAnywhere plan, which may only visit a short list of websites, and Playframe is not on it. '
                'The app on your phone does this sync instead (Playables → Sync now).')
    if isinstance(err, OSError) and not isinstance(err, (ConnectionError, TimeoutError)) and getattr(err, 'filename', None):
        return 'A playable could not be saved on the server: %s' % text[:140]
    return 'Could not reach Playframe: %s' % text[:140]


def pull():
    """Fetch the playables from Playframe from this server. Returns the status dict (also stored)."""
    s = settings()
    page_url = s['url'] + s['page']
    seen = []
    try:
        code, body, _ = _fetch(page_url, LISTING_MAX)
        entries = parse_listing(body.decode('utf-8', 'replace'), page_url)
        if not entries:
            raise content.ContentError('No playables were found on %s. Is the page name right?' % page_url)
        kn = known()
        for e in entries:
            seen.append(e['slug'])
            code, data, etag = _fetch(e['src'], content.HTML_MAX, kn.get(e['slug'], ''))
            if code != 304:
                ingest(e['slug'], e['title'], data, etag)
        finish(seen, 'server')
    except Exception as err:                                         # whatever goes wrong is reported, never raised into a page
        finish([], 'server', friendly(err))
    return status()
