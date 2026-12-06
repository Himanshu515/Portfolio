"""Keeps a copy of everything you change in the app on GitHub, in the same repository as the code (Himanshu515/Portfolio).

What is copied (and nothing else):
  site-data/site.json               the mini projects, apps, playables list and page texts
  site-data/playables/<name>.html   playables you added in the app or that came from Playframe
  site-data/demos/<name>.html       playable web versions of your mini projects
  static/assets/images/u-*          pictures and videos you uploaded in the app (files over 25 MB are left out)
It never touches the code, never deletes your uploaded pictures, and removes a playable or demo from GitHub only after you deleted it in the app.

The login: ~/github_secrets.json = {"token": "...", "repo": "Himanshu515/Portfolio", "branch": "main"}, made by github_setup.py.
The token is a GitHub "fine-grained" token that can only read and write the contents of that one repository. It never appears on any page.
A free PythonAnywhere account may reach github.com, so this runs from the server itself.

When it runs: a few seconds after every change made in the app, every ~15 minutes as a safety net (with the phone's message check), and
when you press "Back up to GitHub now" on the Website page.
"""
import base64
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request

import content
import store

SECRETS_PATH = os.environ.get('HJ_GITHUB_SECRETS', os.path.expanduser('~/github_secrets.json'))
PREFIX = 'site-data'
MANAGED = (PREFIX + '/playables/', PREFIX + '/demos/')       # files here are removed from GitHub when removed in the app
BUDGET_SECONDS = 50


def api_base():
    return os.environ.get('HJ_GITHUB_API', 'https://api.github.com').rstrip('/')


def max_file():
    return int(os.environ.get('HJ_GITHUB_MAX_BYTES', 25 * 1024 * 1024))


class GitHubError(Exception):
    """A problem the owner can read, in plain words."""


def config():
    """The saved login, or None when GitHub backup has not been set up."""
    try:
        with open(SECRETS_PATH, encoding='utf-8') as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return None
    token, repo, branch = str(cfg.get('token', '')).strip(), str(cfg.get('repo', '')).strip(), str(cfg.get('branch', 'main')).strip() or 'main'
    if not token or not re.match(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$', repo) or not re.match(r'^[A-Za-z0-9_./-]+$', branch):
        return None
    return {'token': token, 'repo': repo, 'branch': branch}


# ------------------------------------------------------------------ talking to GitHub

def call(cfg, method, path, body=None, timeout=15):
    url = '%s/repos/%s%s' % (api_base(), cfg['repo'], path)
    data = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        'Authorization': 'Bearer ' + cfg['token'], 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'HJPortfolioBackup/1.0', 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        detail = ''
        try:
            detail = json.loads(e.read().decode('utf-8')).get('message', '')
        except Exception:
            pass
        if e.code == 401:
            raise GitHubError('GitHub did not accept the saved token (it may have expired or been removed). Make a new one and run github_setup.py again.')
        if e.code in (403, 404):
            raise GitHubError('The token cannot change the repository %s (%s). It needs "Contents: Read and write" for that repository.' % (cfg['repo'], detail or e.code))
        if e.code == 422:
            return 422, {'message': detail}
        raise GitHubError('GitHub answered %s: %s' % (e.code, detail[:120]))
    except urllib.error.URLError as e:
        raise GitHubError('Could not reach GitHub: %s' % str(e.reason)[:120])
    except (OSError, ValueError) as e:
        raise GitHubError('Could not talk to GitHub: %s' % str(e)[:120])


def blob_sha(data):
    return hashlib.sha1(b'blob %d\x00' % len(data) + data).hexdigest()


# ------------------------------------------------------------------ what to copy

def snapshot():
    """The files that should be on GitHub right now: {path: bytes}, and the names of files left out because they are too big."""
    d = content._fresh()
    files, skipped = {}, []
    site = {'about': 'A copy of what is edited in the portfolio app. The website itself reads its own database; this is the backup.',
            'items': d['items'], 'playables': d['playables'], 'texts': d['texts']}
    files[PREFIX + '/site.json'] = (json.dumps(site, indent=2, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')

    def add(path, source):
        try:
            if os.path.getsize(source) > max_file():
                skipped.append(os.path.basename(source))
                return
            with open(source, 'rb') as f:
                files[path] = f.read()
        except OSError:
            pass

    for p in d['playables']:
        src = os.path.join(content.play_dir(), p['slug'] + '.html')
        if os.path.isfile(src):
            add('%s/playables/%s.html' % (PREFIX, p['slug']), src)
    for i in d['items']:
        if i['play_file']:
            src = os.path.join(content.demo_dir(), i['play_file'] + '.html')
            if os.path.isfile(src):
                add('%s/demos/%s.html' % (PREFIX, i['play_file']), src)
    names = set(n for i in d['items'] for n in [i['img']] + i['images'] + i['videos'])
    names.add(d['texts'].get('about_photo', ''))
    for n in sorted(names):
        if n.startswith('u-'):
            src = os.path.join(content.img_dir(), n)
            if os.path.isfile(src):
                add('static/assets/images/' + n, src)
    return files, skipped


# ------------------------------------------------------------------ the copy

def _sync_once(cfg, files, started):
    st, ref = call(cfg, 'GET', '/git/ref/heads/' + cfg['branch'])
    head = ref['object']['sha']
    st, commit = call(cfg, 'GET', '/git/commits/' + head)
    base_tree = commit['tree']['sha']
    st, tree = call(cfg, 'GET', '/git/trees/%s?recursive=1' % base_tree, timeout=30)
    if tree.get('truncated'):
        raise GitHubError('The repository is too big to compare in one go; the backup was not made.')
    remote = {t['path']: t['sha'] for t in tree.get('tree', []) if t.get('type') == 'blob'}
    entries = []
    for path, data in sorted(files.items()):
        if remote.get(path) == blob_sha(data):
            continue
        if time.time() - started > BUDGET_SECONDS:
            raise GitHubError('That was a lot to copy; it will carry on at the next check.')
        st, blob = call(cfg, 'POST', '/git/blobs', {'content': base64.b64encode(data).decode('ascii'), 'encoding': 'base64'}, timeout=40)
        entries.append({'path': path, 'mode': '100644', 'type': 'blob', 'sha': blob['sha']})
    for path in remote:
        if path.startswith(MANAGED) and path not in files:
            entries.append({'path': path, 'mode': '100644', 'type': 'blob', 'sha': None})
    if not entries:
        return None, 0
    st, new_tree = call(cfg, 'POST', '/git/trees', {'base_tree': base_tree, 'tree': entries}, timeout=30)
    st, new_commit = call(cfg, 'POST', '/git/commits', {'message': 'Website content update from the app (%d file%s)' % (len(entries), '' if len(entries) == 1 else 's'),
                                                         'tree': new_tree['sha'], 'parents': [head]})
    st, res = call(cfg, 'PATCH', '/git/refs/heads/' + cfg['branch'], {'sha': new_commit['sha'], 'force': False})
    if st == 422:
        return 'moved', 0                                              # something else pushed in between: try again from the new head
    return new_commit['sha'], len(entries)


def sync():
    """Copy the current content to GitHub. Returns the status dict (also stored). Never raises."""
    cfg = config()
    if not cfg:
        return {'ok': False, 'configured': False, 'error': ''}
    if not store.try_lock('github', 120):
        return status()
    started = time.time()
    rev = store.meta_get('content_rev', '0')
    try:
        files, skipped = snapshot()
        sha, count = None, 0
        for _ in range(3):
            sha, count = _sync_once(cfg, files, started)
            if sha != 'moved':
                break
        if sha == 'moved':
            raise GitHubError('GitHub kept changing while copying; it will be tried again.')
        _record(ok=True, rev=rev, commit=sha or store.meta_get('gh_commit', ''), files=count, skipped=skipped, error='')
    except GitHubError as err:
        _record(ok=False, rev=None, error=str(err))
    except Exception as err:                                           # whatever happens, the website keeps working
        _record(ok=False, rev=None, error='The backup stopped: %s' % str(err)[:140])
    finally:
        store.unlock('github')
    return status()


def _record(ok, rev, error, commit='', files=0, skipped=()):
    store.meta_set('gh_attempt_at', time.time())
    store.meta_set('gh_ok', '1' if ok else '0')
    store.meta_set('gh_error', error)
    if ok:
        store.meta_set('gh_rev', rev)
        store.meta_set('gh_at', time.time())
        store.meta_set('gh_files', files)
        store.meta_set('gh_skipped', json.dumps(list(skipped)))
        if commit:
            store.meta_set('gh_commit', commit)


def sync_if_due(min_gap=15):
    """Back up if the content changed since the last good backup. Cheap when there is nothing to do. Never raises."""
    try:
        if not config():
            return
        if store.meta_get('content_rev', '0') == store.meta_get('gh_rev', 'none'):
            return
        failed = store.meta_get('gh_ok') == '0'
        gap = max(min_gap, 300 if failed else 0)                       # after a failure, wait 5 minutes before trying again
        if time.time() - float(store.meta_get('gh_attempt_at', '0') or 0) < gap:
            return
        sync()
    except Exception:
        pass


def status():
    cfg = config()

    def iso(key):
        v = store.meta_get(key)
        return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(float(v))) if v else ''
    try:
        skipped = json.loads(store.meta_get('gh_skipped') or '[]')
    except ValueError:
        skipped = []
    return {'configured': bool(cfg), 'repo': cfg['repo'] if cfg else '', 'ok': store.meta_get('gh_ok') == '1', 'tried': bool(store.meta_get('gh_attempt_at')),
            'at': iso('gh_at'), 'error': store.meta_get('gh_error', '') or '', 'commit': (store.meta_get('gh_commit', '') or '')[:7],
            'files': int(store.meta_get('gh_files', '0') or 0), 'skipped': skipped,
            'current': store.meta_get('content_rev', '0') == store.meta_get('gh_rev', 'none')}
