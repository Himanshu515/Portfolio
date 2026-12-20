"""Everything about the website that can be changed from the app: mini projects, apps, playables and some of the page texts.

Where it lives: the first time something is changed, the lists are stored in the database (table `meta`, keys content_*), and the website reads
them from there. Until then the built-in lists in site_defaults.py are used. If the database cannot be read, the website falls back to the
built-in lists too, so the public pages never break because of this module.

Files you upload from the app:
  images and videos  -> static/assets/images/u-<random>.<ext>      (checked by their first bytes, never by their name)
  a playable's page  -> ~/hj_playables/<slug>.html                  (outside the web folder; served by /play/<slug> in a locked-down sandbox)
  a mini project's   -> ~/hj_demos/<slug>.html                      (outside the web folder; served by /demo/<slug>)
"""
import html as _html
import json
import os
import re
import secrets
import time

from markupsafe import Markup

import store
from site_defaults import APPS, META, PLAYABLES, WORKS

ROOT = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(ROOT, 'static', 'assets', 'images')
LEGACY_PLAY_DIR = os.path.join(ROOT, 'static', 'playables')
HOME = os.path.expanduser('~')


def play_dir():
    return os.environ.get('HJ_PLAY_DIR') or os.path.join(HOME, 'hj_playables')


def demo_dir():
    return os.environ.get('HJ_DEMO_DIR') or os.path.join(HOME, 'hj_demos')


def img_dir():
    return os.environ.get('HJ_IMG_DIR') or IMG_DIR


SECTIONS = ('works', 'apps')
DEFAULT_CATEGORIES = ['Games', 'Tools', 'AR', 'VR']
IMAGE_MAX = 8 * 1024 * 1024
VIDEO_MAX = 60 * 1024 * 1024
HTML_MAX = 5 * 1024 * 1024
NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._ -]{0,118}$')
SLUG_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9-]{0,58}$')
RESERVED = {'works', 'playables', 'apps', 'about', 'contact', 'admin', 'static', 'index', 'submit_form', 'thanks', 'payment', 'play', 'demo',
            'favicon', 'project', 'layout', 'login', 'api', 'new', 'robots', 'sitemap'}


class ContentError(ValueError):
    """A problem the person editing should read, in plain words."""


# ------------------------------------------------------------------ built-in content

def default_items():
    with open(os.path.join(ROOT, 'projects.json'), encoding='utf-8') as f:
        details = json.load(f)
    items = []
    for w in WORKS:
        slug = w['link'].strip('/')[:-5]
        cat, tools, play, play_note = META[slug]
        d = details[slug]
        items.append({'slug': slug, 'section': 'works', 'title': w['title'], 'page_title': d.get('title', w['title']), 'text': w['text'],
                      'cat': cat, 'tools': list(tools), 'genre': '', 'num': d.get('num', ''), 'desc': d.get('desc', ''), 'note': d.get('note', ''),
                      'img': w['img'], 'images': list(d.get('images', [])), 'videos': list(d.get('videos', [])), 'play': play or '',
                      'play_file': '', 'play_note': play_note, 'hidden': False})
    for a in APPS:
        slug = a['link'].strip('/')[:-5]
        d = details[slug]
        items.append({'slug': slug, 'section': 'apps', 'title': a['title'], 'page_title': d.get('title', a['title']), 'text': '', 'cat': 'Game',
                      'tools': ['Unity'], 'genre': a['genre'], 'num': d.get('num', ''), 'desc': d.get('desc', ''), 'note': d.get('note', ''),
                      'img': a['img'], 'images': list(d.get('images', [])), 'videos': list(d.get('videos', [])), 'play': '', 'play_file': '',
                      'play_note': '', 'hidden': False})
    return items


def default_playables():
    return [{'slug': p['slug'], 'title': p['title'], 'source': 'manual', 'legacy': True, 'hidden': False, 'gone': False, 'title_locked': False,
             'etag': '', 'sha': '', 'note': '', 'added': 0} for p in PLAYABLES]


# Page texts you can change. kind: line, text (several lines), url, image, phone.
TEXTS = [
    ('home_roles', 'Home page: your roles (one per line)', 'Game Developer & Playable Ad Developer\nAR/VR Developer', 'text'),
    ('playables_lead', 'Playables page: introduction ({playables} = how many)',
     '{playables} playable demos running right here. Hit play on a card to try it in place, or open it fullscreen. Each one works on desktop and mobile.', 'text'),
    ('works_lead', 'Mini projects page: introduction ({play} = the green PLAY badge)',
     'Games, AR and VR prototypes built in Unity. Projects marked {play} run live in your browser.', 'text'),
    ('apps_lead', 'Apps page: introduction', 'Downloadable games made with the Unity game engine.', 'text'),
    ('contact_lead', 'Contact page: introduction', 'Have a game, an AR/VR idea or a playable ad in mind? Send a message.', 'text'),
    ('about_p1', 'About: paragraph 1',
     'Hello there, I am Himanshu Joshi: a game developer, a playable ad developer and an AR/VR developer. I build things people can play, touch and step into, '
     'from a ten-second playable that runs in a browser tab to a VR room you can walk around in.', 'text'),
    ('about_p2', 'About: paragraph 2 (use [text](/page) for links, {playables} for the count)',
     'As a playable ad developer I make short, polished HTML5 game demos under Playframe Interactive. They are built to load fast, play well with a thumb or a mouse, '
     'and show the core fun of a game in seconds. You can try {playables} of them live on the [Playables](/playables) page.', 'text'),
    ('about_p3', 'About: paragraph 3',
     'As a game and AR/VR developer I work in Unity, with 3D models made in Autodesk Maya. My projects include AR experiences that place restaurant dishes, cars and '
     'houses in the real world, VR prototypes such as a classroom and a password door lock, and downloadable Unity games. I also build smaller tools and classics in '
     'code, like Snake and Tic Tac Toe, which you can play on the [Mini Projects](/works) page.', 'text'),
    ('about_p4', 'About: paragraph 4',
     'I am a committed learner who enjoys the front edge of the technology, and I want to keep making interactive experiences that are fast, fun and a little bit surprising.', 'text'),
    ('about_skills', 'About: what you work with (separate with commas; the first is highlighted)',
     'Playable Ads, HTML5, JavaScript, Unity, Autodesk Maya, AR / VR, Java', 'line'),
    ('about_photo', 'About: your photo', 'Portfolioprofile.jpg', 'image'),
    ('contact_status', 'Contact: availability line (the green dot)', 'Open to new projects', 'line'),
    ('contact_phone', 'Contact: phone number', '+91 91470 04925', 'phone'),
    ('contact_email', 'Contact: email address shown on the site', 'coderboyhimanshu@gmail.com', 'email'),
    ('linkedin_url', 'LinkedIn address (https://...)', 'https://www.linkedin.com/in/himanshu-joshi-386228219/', 'url'),
    ('instagram_url', 'Instagram address (https://...)', 'https://www.instagram.com/_mystique03_/', 'url'),
]
TEXT_DEFAULT = {k: d for k, _l, d, _kind in TEXTS}
TEXT_KIND = {k: kind for k, _l, _d, kind in TEXTS}
TEXT_LABEL = {k: label for k, label, _d, _kind in TEXTS}
EMAIL_RE = re.compile(r'^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$')


# ------------------------------------------------------------------ storage

_cache = {'rev': None, 'data': None, 'view': None}


def _rev():
    try:
        return store.meta_get('content_rev', '0')
    except Exception:
        return 'unreadable'


def _clean(v, n):
    v = '' if v is None else str(v)
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', v).strip()[:n]


def _names(v):
    return [n for n in (v or []) if isinstance(n, str) and NAME_RE.match(n)]


def _norm_item(r):
    section = r.get('section') if r.get('section') in SECTIONS else 'works'
    play = _clean(r.get('play'), 120)
    return {'slug': _clean(r.get('slug'), 60), 'section': section, 'title': _clean(r.get('title'), 100), 'page_title': _clean(r.get('page_title'), 100),
            'text': _clean(r.get('text'), 600), 'cat': _clean(r.get('cat'), 30) or ('Game' if section == 'apps' else 'Games'),
            'tools': [_clean(t, 40) for t in (r.get('tools') or []) if _clean(t, 40)][:12], 'genre': _clean(r.get('genre'), 40),
            'num': _clean(r.get('num'), 12), 'desc': _clean(r.get('desc'), 4000), 'note': _clean(r.get('note'), 600),
            'img': r.get('img') if isinstance(r.get('img'), str) and NAME_RE.match(r.get('img')) else '',
            'images': _names(r.get('images')), 'videos': _names(r.get('videos')),
            'play': play if re.match(r'^[A-Za-z0-9/_.-]{1,120}$', play) and '..' not in play else '',
            'play_file': _clean(r.get('play_file'), 60) if SLUG_RE.match(_clean(r.get('play_file'), 60) or '-') else '',
            'play_note': _clean(r.get('play_note'), 600), 'hidden': bool(r.get('hidden'))}


def _norm_playable(r):
    return {'slug': _clean(r.get('slug'), 60), 'title': _clean(r.get('title'), 100), 'source': 'playframe' if r.get('source') == 'playframe' else 'manual',
            'legacy': bool(r.get('legacy')), 'hidden': bool(r.get('hidden')), 'gone': bool(r.get('gone')), 'title_locked': bool(r.get('title_locked')),
            'etag': _clean(r.get('etag'), 200), 'sha': _clean(r.get('sha'), 80), 'note': _clean(r.get('note'), 200),
            'added': r.get('added') if isinstance(r.get('added'), (int, float)) else 0}


def _load():
    raw_items = store.meta_get('content_items')
    raw_play = store.meta_get('content_playables')
    raw_texts = store.meta_get('content_texts')
    items = [_norm_item(i) for i in json.loads(raw_items)] if raw_items else default_items()
    playables = [_norm_playable(p) for p in json.loads(raw_play)] if raw_play else default_playables()
    texts = {k: str(v) for k, v in json.loads(raw_texts).items() if k in TEXT_DEFAULT} if raw_texts else {}
    items = [i for i in items if SLUG_RE.match(i['slug']) and i['title']]
    playables = [p for p in playables if SLUG_RE.match(p['slug']) and p['title']]
    return {'items': items, 'playables': playables, 'texts': texts}


def data():
    """The current content. Never raises: if anything is wrong with the stored copy, the built-in content is returned."""
    rev = _rev()
    if _cache['data'] is not None and _cache['rev'] == rev:
        return _cache['data']
    try:
        d = _load()
    except Exception:
        d = {'items': default_items(), 'playables': default_playables(), 'texts': {}}
    _cache.update(rev=rev, data=d, view=None)
    return d


def _fresh():
    """For changes: read the stored copy again (never a cached one) so two quick changes cannot overwrite each other."""
    try:
        return _load()
    except Exception:
        return {'items': default_items(), 'playables': default_playables(), 'texts': {}}


def _commit(d):
    store.meta_set('content_items', json.dumps(d['items'], ensure_ascii=False))
    store.meta_set('content_playables', json.dumps(d['playables'], ensure_ascii=False))
    store.meta_set('content_texts', json.dumps(d['texts'], ensure_ascii=False))
    store.meta_set('content_rev', repr(time.time()))
    _cache.update(rev=None, data=None, view=None)


# ------------------------------------------------------------------ what the public pages use

def view():
    d = data()
    if _cache['view'] is not None:
        return _cache['view']
    works, apps, details, order, titles, covers = [], [], {}, {'works': [], 'apps': []}, {}, {}
    for i in d['items']:
        if i['hidden']:
            continue
        link = '/%s.html' % i['slug']
        titles[link] = i['title']
        covers[link] = i['img']
        order[i['section']].append(link)
        playable = bool(i['play'] or i['play_file'])
        if i['section'] == 'works':
            works.append({'title': i['title'], 'img': i['img'], 'link': link, 'text': i['text'], 'cat': i['cat'], 'tools': i['tools'], 'playable': playable})
        else:
            apps.append({'title': i['title'], 'img': i['img'], 'link': link, 'genre': i['genre']})
        details[i['slug']] = {'slug': i['slug'], 'num': i['num'], 'title': i['page_title'] or i['title'], 'desc': i['desc'], 'note': i['note'],
                              'images': i['images'], 'videos': i['videos'], 'section': i['section'], 'cat': i['cat'], 'tools': i['tools'],
                              'genre': i['genre'], 'play': i['play'], 'play_demo': bool(i['play_file']), 'play_note': i['play_note'], 'link': link}
    cats = [c for c in DEFAULT_CATEGORIES if any(w['cat'] == c for w in works)]
    cats += sorted({w['cat'] for w in works} - set(cats))
    shown = [p for p in d['playables'] if not p['hidden'] and not p['gone']]
    v = {'works': works, 'apps': apps, 'playables': shown, 'cats': cats, 'details': details, 'order': order, 'titles': titles, 'covers': covers}
    _cache['view'] = v
    return v


def counts():
    v = view()
    return {'playables': len(v['playables']), 'works': len(v['works']), 'apps': len(v['apps'])}


# ------------------------------------------------------------------ page texts

def text(key):
    value = data()['texts'].get(key)
    return value if value is not None and value != '' else TEXT_DEFAULT.get(key, '')


_LINK_RE = re.compile(r'\[([^\[\]]{1,80})\]\((/[^\s()]{0,200}|https://[^\s()]{1,300})\)')


def rich(key_or_text, is_key=True):
    """Page text -> safe HTML: everything is escaped first; then only [label](/page or https://...) links and the few {tokens} are turned on."""
    raw = text(key_or_text) if is_key else key_or_text
    c = counts()
    out = _html.escape(raw, quote=True)
    out = out.replace('{playables}', str(c['playables'])).replace('{works}', str(c['works'])).replace('{apps}', str(c['apps']))
    out = out.replace('{play}', '<b class="lead-badge">PLAY</b>')

    def link(m):
        target = m.group(2)
        if target.startswith('//'):
            return m.group(0)
        extra = ' target="_blank" rel="noopener"' if target.startswith('https://') else ''
        return '<a class="inline" href="%s"%s>%s</a>' % (target, extra, m.group(1))
    return Markup(_LINK_RE.sub(link, out))


def lines(key):
    return [ln.strip() for ln in text(key).splitlines() if ln.strip()]


def br(key):
    return Markup('<br>').join(Markup.escape(ln) for ln in lines(key))


def skills():
    parts = [s.strip() for s in text('about_skills').split(',') if s.strip()]
    return parts[:14]


def phone_href(value):
    digits = re.sub(r'[^\d+]', '', value or '')
    return 'tel:' + digits if digits else ''


def text_fields():
    d = data()['texts']
    return [{'key': k, 'label': label, 'kind': kind, 'value': d.get(k, ''), 'default': dflt, 'current': text(k), 'custom': k in d and d[k] != ''}
            for k, label, dflt, kind in TEXTS]


def save_texts(values, reset):
    """values: key -> new text (only the keys that were sent); reset: keys to put back to the original."""
    d = _fresh()
    for k in reset:
        d['texts'].pop(k, None)
    for k, v in values.items():
        if k not in TEXT_DEFAULT or k in reset:
            continue
        kind = TEXT_KIND[k]
        if kind == 'text':
            v = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', v or '').replace('\r\n', '\n').strip()[:4000]
        else:
            v = _clean(v, 300)
        if v == '' or v == TEXT_DEFAULT[k]:
            d['texts'].pop(k, None)
            continue
        if kind == 'url' and not re.match(r'^https://[^\s<>"\']{3,280}$', v):
            raise ContentError('"%s" must be a full address starting with https://' % TEXT_LABEL[k])
        if kind == 'email' and not EMAIL_RE.match(v):
            raise ContentError('"%s" is not a valid email address.' % TEXT_LABEL[k])
        if kind == 'phone' and len(re.sub(r'\D', '', v)) < 6:
            raise ContentError('"%s" does not look like a phone number.' % TEXT_LABEL[k])
        if kind == 'image' and not NAME_RE.match(v):
            raise ContentError('That photo name is not valid.')
        d['texts'][k] = v
    _commit(d)


# ------------------------------------------------------------------ uploads

def sniff_image(head):
    if head[:8] == b'\x89PNG\r\n\x1a\n':
        return 'png'
    if head[:3] == b'\xff\xd8\xff':
        return 'jpg'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'webp'
    if head[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    return None


def sniff_video(head):
    if head[4:8] == b'ftyp':
        return 'mp4'
    if head[:4] == b'\x1a\x45\xdf\xa3':
        return 'webm'
    return None


def save_media(fs, kind):
    """Save an uploaded image or video (a werkzeug FileStorage). Returns the new file name. The type is decided by the file's first bytes."""
    head = fs.stream.read(16)
    fs.stream.seek(0)
    ext = sniff_image(head) if kind == 'image' else sniff_video(head)
    if not ext:
        raise ContentError('That file is not a %s I can use. Images: PNG, JPG, WebP or GIF. Videos: MP4 or WebM.' % kind)
    os.makedirs(img_dir(), exist_ok=True)
    name = 'u-%s.%s' % (secrets.token_hex(6), ext)
    path = os.path.join(img_dir(), name)
    fs.save(path)
    if os.path.getsize(path) > (IMAGE_MAX if kind == 'image' else VIDEO_MAX):
        os.remove(path)
        raise ContentError('That %s is too big (limit %d MB).' % (kind, (IMAGE_MAX if kind == 'image' else VIDEO_MAX) // 1048576))
    return name


def check_html(data_bytes):
    """A playable / demo page must be one self-contained HTML file. Returns the text."""
    if not data_bytes:
        raise ContentError('That file is empty.')
    if len(data_bytes) > HTML_MAX:
        raise ContentError('That page is too big (limit %d MB).' % (HTML_MAX // 1048576))
    try:
        text_ = data_bytes.decode('utf-8')
    except UnicodeDecodeError:
        raise ContentError('That file is not a UTF-8 HTML page.')
    if not re.search(r'<!doctype html|<html', text_[:4096], re.I):
        raise ContentError('That file does not look like an HTML page.')
    return text_


def write_atomic(path, data_bytes):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp-' + secrets.token_hex(4)
    with open(tmp, 'wb') as f:
        f.write(data_bytes)
    os.replace(tmp, path)


def slugify(title, taken):
    base = re.sub(r'[^a-z0-9]+', '-', (title or '').lower()).strip('-')[:40] or 'project'
    slug, n = base, 2
    while slug in taken or slug in RESERVED or slug.lower() in {t.lower() for t in taken}:
        slug = '%s-%d' % (base, n)
        n += 1
    return slug


def taken_slugs():
    names = {i['slug'] for i in data()['items']} | {p['slug'] for p in data()['playables']}
    try:
        names |= {f[:-5] for f in os.listdir(os.path.join(ROOT, 'templates')) if f.endswith('.html')}
    except OSError:
        pass
    return names


# ------------------------------------------------------------------ mini projects and apps (admin)

def all_items(section=None):
    return [i for i in data()['items'] if section is None or i['section'] == section]


def get_item(slug):
    return next((i for i in data()['items'] if i['slug'] == slug), None)


def save_item(item, is_new=False):
    """Store one item (a dict like the ones from all_items). New items go to the end of their section."""
    item = _norm_item(item)
    if not item['title']:
        raise ContentError('Please give it a title.')
    d = _fresh()
    if is_new:
        if any(i['slug'] == item['slug'] for i in d['items']):
            raise ContentError('That address is already used.')
        used = [int(i['num']) for i in d['items'] if i['section'] == item['section'] and i['num'].isdigit()]
        item['num'] = '%03d' % (max(used + [0]) + 1)
        d['items'].append(item)
    else:
        for n, i in enumerate(d['items']):
            if i['slug'] == item['slug']:
                item['num'] = i['num']
                d['items'][n] = item
                break
        else:
            raise ContentError('That item no longer exists.')
    _commit(d)
    return item


def delete_item(slug):
    d = _fresh()
    d['items'] = [i for i in d['items'] if i['slug'] != slug]
    _commit(d)


def move_item(slug, delta):
    """Move one step up (-1) or down (+1) among the items of the same section."""
    d = _fresh()
    idx = [n for n, i in enumerate(d['items']) if i['slug'] == slug]
    if not idx:
        return
    n = idx[0]
    same = [m for m, i in enumerate(d['items']) if i['section'] == d['items'][n]['section']]
    pos = same.index(n) + delta
    if 0 <= pos < len(same):
        m = same[pos]
        d['items'][n], d['items'][m] = d['items'][m], d['items'][n]
        _commit(d)


# ------------------------------------------------------------------ playables (admin)

def all_playables():
    return list(data()['playables'])


def get_playable(slug):
    return next((p for p in data()['playables'] if p['slug'] == slug), None)


def playable_file(slug):
    for folder in (play_dir(), LEGACY_PLAY_DIR):
        path = os.path.join(folder, slug + '.html')
        if SLUG_RE.match(slug) and os.path.isfile(path):
            return path
    return None


def update_playables(fn):
    """Run fn(list_of_playables) on a fresh copy and store the result (fn edits the list in place)."""
    d = _fresh()
    fn(d['playables'])
    d['playables'] = [_norm_playable(p) for p in d['playables']]
    _commit(d)


def add_manual_playable(title, html_bytes):
    check_html(html_bytes)
    title = _clean(title, 100)
    if not title:
        raise ContentError('Please give the playable a name.')
    slug = slugify(title, taken_slugs())
    write_atomic(os.path.join(play_dir(), slug + '.html'), html_bytes)
    update_playables(lambda ps: ps.append({'slug': slug, 'title': title, 'source': 'manual', 'legacy': False, 'hidden': False, 'gone': False,
                                           'title_locked': True, 'etag': '', 'sha': '', 'note': '', 'added': time.time()}))
    return slug


def move_playable(slug, delta):
    def go(ps):
        n = next((k for k, p in enumerate(ps) if p['slug'] == slug), None)
        if n is not None and 0 <= n + delta < len(ps):
            ps[n], ps[n + delta] = ps[n + delta], ps[n]
    update_playables(go)


def remove_playable(slug):
    p = get_playable(slug)

    def drop(ps):
        ps[:] = [x for x in ps if x['slug'] != slug]
    update_playables(drop)
    if p and not p['legacy']:
        try:
            os.remove(os.path.join(play_dir(), slug + '.html'))
        except OSError:
            pass
