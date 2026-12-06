"""Editing the website from the app (and from a browser): mini projects, apps, playables and page texts.

Everything here sits behind the same pairing + password as the inbox. The three /playframe/... routes are the exception: they are for the app's
background Playframe sync and need only the paired phone (like /notify), because a background task must not keep your sign-in alive.
"""
import json
import os
import time
from datetime import datetime, timezone

from urllib.parse import unquote

from flask import Response, abort, redirect, request, url_for

import content
import github_backup
import playframe
from admin import APP_AGENT, bp, login_required, page, with_counts

MAX_BODY = 95 * 1024 * 1024          # one form with its files
MAX_SHOTS = 12


def _ctx(**kw):
    kw.setdefault('section', 'site')
    return with_counts(view='', **kw)


def _pf():
    """Playframe's last-sync status, with the time as an ISO string the page turns into local time."""
    st = dict(playframe.status())
    st['iso'] = datetime.fromtimestamp(st['at'], timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if st.get('at') else ''
    return st


def _too_big():
    return request.content_length is not None and request.content_length > MAX_BODY


def _ok_or_back(message=None):
    return redirect(url_for('admin.site_home', ok=message) if message else url_for('admin.site_home'))


# ------------------------------------------------------------------ overview

@bp.route('/site')
@login_required
def site_home():
    c = content.counts()
    items = content.all_items()
    hidden = sum(1 for i in items if i['hidden']) + sum(1 for p in content.all_playables() if p['hidden'] or p['gone'])
    return page('admin/site_home.html', **_ctx(c=c, hidden=hidden, pf=_pf(), pfs=playframe.settings(), gh=github_backup.status(), ok=request.args.get('ok', ''),
                                              error=request.args.get('error', '')))


@bp.route('/site/github', methods=['POST'])
@login_required
def site_github():
    st = github_backup.sync()
    if not st.get('configured'):
        return redirect(url_for('admin.site_home', error='The GitHub backup is not set up yet (see the instructions on this page).'))
    if st.get('ok'):
        return redirect(url_for('admin.site_home', ok='GitHub is up to date.' + (' Copied %d file%s.' % (st['files'], '' if st['files'] == 1 else 's') if st.get('files') else '')))
    return redirect(url_for('admin.site_home', error=st.get('error') or 'The backup did not work.'))


# ------------------------------------------------------------------ mini projects and apps

@bp.route('/site/list/<section>')
@login_required
def site_list(section):
    if section not in content.SECTIONS:
        abort(404)
    return page('admin/site_list.html', **_ctx(sec=section, items=content.all_items(section), ok=request.args.get('ok', '')))


def _split_tools(raw):
    return [t.strip() for t in (raw or '').replace('\n', ',').split(',') if t.strip()]


def _blank_item(section):
    return {'slug': '', 'section': section, 'title': '', 'page_title': '', 'text': '', 'cat': 'Game' if section == 'apps' else 'Games', 'tools': [],
            'genre': '', 'num': '', 'desc': '', 'note': '', 'img': '', 'images': [], 'videos': [], 'play': '', 'play_file': '', 'play_note': '', 'hidden': False}


def _form_page(item, is_new, error='', status=200):
    cats = list(content.DEFAULT_CATEGORIES)
    for i in content.all_items('works'):
        if i['cat'] not in cats:
            cats.append(i['cat'])
    return page('admin/site_item.html', status, **_ctx(item=item, is_new=is_new, error=error, cats=cats))


def _apply_form(existing, section):
    """Build the item from the submitted form, saving uploaded files. Returns (item, new_files); on a problem raises ContentError."""
    f = request.form
    item = dict(existing)
    title = (f.get('title') or '').strip()
    if not title:
        raise content.ContentError('Please give it a title.')
    old_title = existing.get('title', '')
    item['title'] = title
    if not existing.get('page_title') or existing.get('page_title') == old_title:
        item['page_title'] = title
    item['text'] = (f.get('text') or '').strip()
    item['desc'] = (f.get('desc') or '').strip()
    item['note'] = (f.get('note') or '').strip()
    item['play_note'] = (f.get('play_note') or '').strip()
    item['hidden'] = bool(f.get('hidden'))
    if section == 'works':
        item['cat'] = (f.get('cat_new') or f.get('cat') or 'Games').strip() or 'Games'
        item['tools'] = _split_tools(f.get('tools'))
    else:
        item['genre'] = (f.get('genre') or '').strip()
        item['tools'] = _split_tools(f.get('tools')) or ['Unity']

    saved = []

    def media(field, kind):
        out = []
        for fs in request.files.getlist(field):
            if fs and fs.filename:
                name = content.save_media(fs, kind)
                saved.append(name)
                out.append(name)
        return out

    try:
        cover = media('cover', 'image')
        if cover:
            item['img'] = cover[-1]
        drop = set(f.getlist('images_remove'))
        item['images'] = [n for n in item['images'] if n not in drop] + media('images_add', 'image')
        drop = set(f.getlist('videos_remove'))
        item['videos'] = [n for n in item['videos'] if n not in drop] + media('videos_add', 'video')
        if len(item['images']) > MAX_SHOTS or len(item['videos']) > MAX_SHOTS:
            raise content.ContentError('That is too many pictures or videos for one page (limit %d each).' % MAX_SHOTS)
        web = request.files.get('web')
        if section == 'works':
            if f.get('web_remove'):
                item['play'], item['play_file'] = '', ''
            if web and web.filename:
                data = web.stream.read(content.HTML_MAX + 1)
                content.check_html(data)
                content.write_atomic(os.path.join(content.demo_dir(), item['slug'] + '.html'), data)
                item['play_file'], item['play'] = item['slug'], ''
    except content.ContentError:
        for name in saved:                                           # do not leave half of an upload behind
            try:
                os.remove(os.path.join(content.img_dir(), name))
            except OSError:
                pass
        raise
    return item


@bp.route('/site/new/<section>', methods=['GET', 'POST'])
@login_required
def site_new(section):
    if section not in content.SECTIONS:
        abort(404)
    item = _blank_item(section)
    if request.method == 'GET':
        return _form_page(item, True)
    if _too_big():
        return _form_page(item, True, 'The files are too big together (limit %d MB).' % (MAX_BODY // 1048576), 413)
    item['slug'] = content.slugify(request.form.get('title', ''), content.taken_slugs())
    try:
        item = _apply_form(item, section)
        if not item['img']:
            raise content.ContentError('Please choose a cover picture (the image shown on the card).')
        saved = content.save_item(item, is_new=True)
    except content.ContentError as err:
        shown = dict(item, title=request.form.get('title', ''), text=request.form.get('text', ''), desc=request.form.get('desc', ''))
        return _form_page(shown, True, str(err), 400)
    return redirect(url_for('admin.site_list', section=section, ok='Added “%s”.' % saved['title']))


@bp.route('/site/item/<slug>', methods=['GET', 'POST'])
@login_required
def site_item(slug):
    item = content.get_item(slug)
    if not item:
        abort(404)
    if request.method == 'GET':
        return _form_page(item, False)
    if _too_big():
        return _form_page(item, False, 'The files are too big together (limit %d MB).' % (MAX_BODY // 1048576), 413)
    try:
        updated = _apply_form(item, item['section'])
        content.save_item(updated)
    except content.ContentError as err:
        return _form_page(dict(item, title=request.form.get('title', item['title'])), False, str(err), 400)
    return redirect(url_for('admin.site_list', section=item['section'], ok='Saved “%s”.' % updated['title']))


@bp.route('/site/item/<slug>/move', methods=['POST'])
@login_required
def site_move(slug):
    item = content.get_item(slug)
    if not item:
        abort(404)
    content.move_item(slug, -1 if request.form.get('dir') == 'up' else 1)
    return redirect(url_for('admin.site_list', section=item['section']))


@bp.route('/site/item/<slug>/toggle', methods=['POST'])
@login_required
def site_toggle(slug):
    item = content.get_item(slug)
    if not item:
        abort(404)
    item = dict(item, hidden=not item['hidden'])
    content.save_item(item)
    return redirect(url_for('admin.site_list', section=item['section'], ok=('Hidden: ' if item['hidden'] else 'Showing: ') + item['title']))


@bp.route('/site/item/<slug>/delete', methods=['GET', 'POST'])
@login_required
def site_delete(slug):
    item = content.get_item(slug)
    if not item:
        abort(404)
    if request.method == 'POST' and request.form.get('confirm') == '1':
        content.delete_item(slug)
        if item['play_file']:
            try:
                os.remove(os.path.join(content.demo_dir(), item['play_file'] + '.html'))
            except OSError:
                pass
        return redirect(url_for('admin.site_list', section=item['section'], ok='Deleted “%s”.' % item['title']))
    return page('admin/site_confirm.html', **_ctx(what='“%s” (the page %s.html and its card)' % (item['title'], slug), action=url_for('admin.site_delete', slug=slug),
                                                  back=url_for('admin.site_item', slug=slug), hide_url=url_for('admin.site_toggle', slug=slug), can_hide=not item['hidden']))


# ------------------------------------------------------------------ playables

@bp.route('/site/playables')
@login_required
def site_playables():
    return page('admin/site_playables.html', **_ctx(items=content.all_playables(), pf=_pf(), pfs=playframe.settings(), ok=request.args.get('ok', ''),
                                                    error=request.args.get('error', '')))


@bp.route('/site/playables/add', methods=['POST'])
@login_required
def site_playable_add():
    if _too_big():
        return redirect(url_for('admin.site_playables', error='That file is too big.'))
    fs = request.files.get('file')
    try:
        if not fs or not fs.filename:
            raise content.ContentError('Please choose the playable’s HTML file.')
        slug = content.add_manual_playable(request.form.get('title', ''), fs.stream.read(content.HTML_MAX + 1))
    except content.ContentError as err:
        return redirect(url_for('admin.site_playables', error=str(err)))
    return redirect(url_for('admin.site_playables', ok='Added. It is live at /play/%s' % slug))


@bp.route('/site/playables/<slug>/save', methods=['POST'])
@login_required
def site_playable_save(slug):
    title = (request.form.get('title') or '').strip()[:100]
    if not content.get_playable(slug):
        abort(404)
    if not title:
        return redirect(url_for('admin.site_playables', error='The name cannot be empty.'))

    def go(ps):
        for p in ps:
            if p['slug'] == slug:
                p['title'], p['title_locked'] = title, True
    content.update_playables(go)
    return redirect(url_for('admin.site_playables', ok='Renamed to “%s”.' % title))


@bp.route('/site/playables/<slug>/toggle', methods=['POST'])
@login_required
def site_playable_toggle(slug):
    p = content.get_playable(slug)
    if not p:
        abort(404)

    def go(ps):
        for x in ps:
            if x['slug'] == slug:
                x['hidden'] = not x['hidden']
                if not x['hidden'] and x['gone']:
                    x['gone'] = False                                # you chose to show it again
    content.update_playables(go)
    return redirect(url_for('admin.site_playables', ok=('Hidden: ' if not p['hidden'] else 'Showing: ') + p['title']))


@bp.route('/site/playables/<slug>/move', methods=['POST'])
@login_required
def site_playable_move(slug):
    if not content.get_playable(slug):
        abort(404)
    content.move_playable(slug, -1 if request.form.get('dir') == 'up' else 1)
    return redirect(url_for('admin.site_playables'))


@bp.route('/site/playables/<slug>/delete', methods=['GET', 'POST'])
@login_required
def site_playable_delete(slug):
    p = content.get_playable(slug)
    if not p:
        abort(404)
    if request.method == 'POST' and request.form.get('confirm') == '1':
        content.remove_playable(slug)
        return redirect(url_for('admin.site_playables', ok='Deleted “%s”.' % p['title']))
    note = ' It comes from Playframe, so the next sync would bring it back unless you hide it instead.' if p['source'] == 'playframe' and not p['gone'] else ''
    return page('admin/site_confirm.html', **_ctx(what='the playable “%s”.%s' % (p['title'], note), action=url_for('admin.site_playable_delete', slug=slug),
                                                  back=url_for('admin.site_playables'), hide_url=url_for('admin.site_playable_toggle', slug=slug),
                                                  can_hide=not p['hidden']))


@bp.route('/site/playframe', methods=['POST'])
@login_required
def site_playframe_save():
    try:
        playframe.save_settings(request.form.get('url'), bool(request.form.get('auto')), request.form.get('page'))
    except content.ContentError as err:
        return redirect(url_for('admin.site_playables', error=str(err)))
    return redirect(url_for('admin.site_playables', ok='Playframe settings saved.'))


@bp.route('/site/playframe/pull', methods=['POST'])
@login_required
def site_playframe_pull():
    st = playframe.pull()
    if st.get('ok'):
        return redirect(url_for('admin.site_playables', ok='Synced from the server: %d new, %d updated.' % (len(st.get('new', [])), len(st.get('updated', [])))))
    return redirect(url_for('admin.site_playables', error=st.get('error') or 'The sync did not work.'))


# ------------------------------------------------------------------ page texts

@bp.route('/site/text', methods=['GET', 'POST'])
@login_required
def site_text():
    if request.method == 'GET':
        return page('admin/site_text.html', **_ctx(fields=content.text_fields(), error='', ok=request.args.get('ok', '')))
    if _too_big():
        return page('admin/site_text.html', 413, **_ctx(fields=content.text_fields(), error='That photo is too big.', ok=''))
    values, reset = {}, set()
    for f in content.text_fields():
        k = f['key']
        if request.form.get('r_' + k):
            reset.add(k)
        elif k in ('about_photo',):
            continue
        elif ('t_' + k) in request.form:
            values[k] = request.form.get('t_' + k, '')
    try:
        photo = request.files.get('photo')
        if photo and photo.filename and 'about_photo' not in reset:
            values['about_photo'] = content.save_media(photo, 'image')
        content.save_texts(values, reset)
    except content.ContentError as err:
        return page('admin/site_text.html', 400, **_ctx(fields=content.text_fields(), error=str(err), ok=''))
    return redirect(url_for('admin.site_text', ok='Saved. The website shows it now.'))


# ------------------------------------------------------------------ Playframe: the app's background sync (paired phone only, no sign-in)

def _relay_guard():
    if request.headers.get('X-Requested-With') != APP_AGENT:
        abort(404)


@bp.route('/playframe/plan', methods=['POST'])
def pf_plan():
    """What the app should fetch: where Playframe is, and which playables (with their ETags) the website already has."""
    _relay_guard()
    s = playframe.settings()
    return Response(json.dumps({'enabled': s['auto'], 'base': s['url'], 'page': s['page'], 'known': playframe.known()}), mimetype='application/json')


@bp.route('/playframe/push', methods=['POST'])
def pf_push():
    """One playable from Playframe. The page itself is the request body; the name, title and ETag are in headers."""
    _relay_guard()
    if request.content_length is not None and request.content_length > content.HTML_MAX:
        abort(413)
    body = request.get_data(cache=False)
    title = unquote(request.headers.get('X-PF-Title', ''))           # the app sends the title percent-encoded (headers can only carry plain ASCII)
    try:
        result = playframe.ingest(request.headers.get('X-PF-Slug', ''), title, body, request.headers.get('X-PF-Etag', '')[:200])
    except content.ContentError as err:
        return Response(json.dumps({'ok': False, 'error': str(err)}), status=422, mimetype='application/json')
    return Response(json.dumps({'ok': True, 'result': result}), mimetype='application/json')


@bp.route('/playframe/done', methods=['POST'])
def pf_done():
    """The app has read Playframe's whole list. Body: JSON {"seen": [slugs], "error": ""}."""
    _relay_guard()
    try:
        info = json.loads(request.get_data(cache=False)[:200000] or b'{}')
        seen = [str(s) for s in info.get('seen', [])][:200]
        error = str(info.get('error') or '')[:300]
    except (ValueError, AttributeError):
        seen, error = [], 'unreadable report'
    playframe.finish(seen, 'phone', error)
    st = playframe.status()
    return Response(json.dumps({'ok': True, 'new': len(st.get('new', [])), 'updated': len(st.get('updated', [])), 'gone': len(st.get('gone', []))}),
                    mimetype='application/json')
