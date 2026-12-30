# -*- coding: utf-8 -*-
"""The library over the REST API: themes, their files, backup and restore.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import json
import os
import shutil
import tempfile
import time
import zipfile

from .base import CHUNK, KINDS, WIN_RESERVED, ZT_AUTHOR, ZT_NAME, ZT_VERSION
from .files import (
    Refuse, ZIP_ERRORS, allowed_types, file_name_ok, replace_retry, sniff, temp_beside, theme_name_ok, type_ok,
    unsafe_entry_name, upload_name, upload_name_ok, zip_entry_count)
from .common import ASSET_EXT, ApiError, MAX_ASSET_UPLOAD, MAX_RESTORE, MAX_THUMB, THUMB_EXTS, mime_of
from .store import Budget

MAX_BACKUP_ENTRIES = 5000   # themes and their thumbnails in one backup

STORE_ERRORS = {
    'invalid-name': (400, 'invalid theme name (letters, digits, . - _ only, 40 at most)'),
    'exists': (409, 'a theme with that name already exists'),
    'not-found': (404, 'no such theme'),
    'write-failed': (500, 'the theme could not be written'),
    'changed': (409, 'the theme was changed in another window'),
}


class LibraryApi:
    """/api/v1/themes, /import, /backup, /restore."""

    # -- themes
    def _api_theme_create(self):
        store = self.store
        body = self._json_body()
        name = body.get('name')
        if not isinstance(name, str):
            raise ApiError(400, 'invalid-name', 'name is required')
        author, desc = self._field(body, 'author', 80), self._field(body, 'description', 1000, True)
        values, dropped = self._settings(body, False)
        frm = body.get('from') or ''
        if not isinstance(frm, str):
            raise ApiError(400, 'bad-field', 'from must be the name of a theme')
        err = store.api_create(name, author, desc, values, frm)
        if err:
            raise self._store_error(err, frm if err == 'not-found' else name)
        d = store.detail(name)
        self._api_send(dict(d, dropped=dropped), 201)

    def _api_theme_put(self, name):
        store = self.store
        self._theme_arg(name, self._want())
        body = self._json_body()
        author, desc = self._field(body, 'author', 80), self._field(body, 'description', 1000, True)
        values, dropped = self._settings(body, True)
        rev = body.get('rev', '')
        if not isinstance(rev, str):
            raise ApiError(400, 'bad-field', 'rev must be a text')
        with store.lock:        # the answer is about this save, also when a rename waits for it
            err = store.api_update(name, values, author, desc, rev)
            if err:
                raise self._store_error(err, name)
            d = store.detail(name)
        self._api_send(dict(d, dropped=dropped))

    def _api_theme_delete(self, name):
        self._theme_arg(name)
        err = self.store.api_delete(name)
        if err:
            raise self._store_error(err, name)
        self.be.gallery_moved(name)
        self._api_send({'deleted': name})

    def _api_theme_dup(self, name):
        self._theme_arg(name, self._want())
        to = self._json_body().get('to')
        if not isinstance(to, str):
            raise ApiError(400, 'invalid-name', 'to (the new name) is required')
        err = self.store.api_create(to, None, None, None, name)
        if err:
            raise self._store_error(err, to)
        self._api_send(self.store.detail(to), 201)

    def _api_theme_rename(self, name):
        self._theme_arg(name, self._want())
        to = self._json_body().get('to')
        if not isinstance(to, str):
            raise ApiError(400, 'invalid-name', 'to (the new name) is required')
        err = self.store.api_rename(name, to)
        if err:
            raise self._store_error(err, to)
        self.be.gallery_moved(name, to)
        try:
            d = self.store.detail(to)
        except OSError:         # renamed, but its file cannot be read just now
            d = {'name': to}
        self._api_send(d)

    def _api_pack(self, name, q):
        store = self.store
        self._theme_arg(name)
        err, plan = store.pack_plan(name)
        if err:
            raise ApiError(400, 'pack-failed', err)
        if q.get('check') == '1':
            return self._api_send({'files': len(plan['files']), 'size': plan['size'], 'missing': plan['missing']})
        try:
            tmp, size = store.pack_zip(plan)
        except Refuse as e:
            raise ApiError(400, 'pack-failed', str(e))
        with tmp:
            self._begin(200, 'application/zip', size, {'Cache-Control': 'no-store',
                                                       'Content-Disposition': 'attachment; filename="%s.ztheme"' % name})
            shutil.copyfileobj(tmp, self.wfile, CHUNK)

    def _api_import(self, q):
        store = self.store
        want = self._want()
        replace = q.get('replace', '')
        if replace and (not theme_name_ok(replace) or not store.exists(replace)):
            self._refuse_body(want, ApiError(404, 'not-found', 'no theme ' + replace[:60]))
        if want == 0 or want > (4 << 30):
            self._refuse_body(want, ApiError(413 if want else 400, 'too-large' if want else 'empty',
                                             'file too big (4 GB at most)' if want else 'empty file'))
        tmp = self._recv_temp(want, '.studio-import-')
        left = []
        try:
            err, theme = store.install_file(tmp, (q.get('name') or 'theme.ztheme')[:200], replace, activate=False, left=left)
        finally:
            self._unlink(tmp)
        if err:
            self.be.log.add('api: import %s: %s' % (q.get('name', ''), err))
            raise ApiError(400, 'bad-pack', err)
        self._api_send({'theme': theme, 'left': left[:50]}, 201)

    # -- files of a theme
    def _api_asset_post(self, name, kind, q):
        be, store = self.be, self.store
        want = self._want()
        self._theme_arg(name, want)

        def refuse(err):
            self._refuse_body(want, err)
        if kind not in KINDS:
            refuse(ApiError(400, 'invalid-kind', 'kind must be wallpapers, icons or fonts'))
        raw = q.get('filename', '')
        if not raw or len(raw) > 255:
            refuse(ApiError(400, 'bad-filename', 'filename is missing or too long'))
        file = upload_name(raw)
        dot = file.rfind('.')
        ext = file[dot + 1:].lower() if dot > 0 else ''
        if ext not in ASSET_EXT[kind]:
            refuse(ApiError(415, 'bad-type', 'a %s file must be one of: %s' % (kind, ', '.join(ASSET_EXT[kind]))))
        file = file[:dot + 1] + ext
        if WIN_RESERVED.match(file.split('.')[0]):
            file = 'f-' + file
        if not file_name_ok(file):
            refuse(ApiError(400, 'bad-filename', 'that file name cannot be used'))
        if want == 0:
            refuse(ApiError(400, 'empty', 'empty file'))
        if want > MAX_ASSET_UPLOAD:
            refuse(ApiError(413, 'too-large', 'file too big (512 MB at most)'))
        with store.follow(name) as theme:
            why = self._recv_checked(os.path.join(store.theme_dir_of(name, kind), file), want, allowed_types(kind, file), theme)
            name = theme[0] or name
        if why:
            be.log.add('api: upload %s/%s to %s: %s' % (kind, file, name, why))
            raise {'bad-type': ApiError(415, 'bad-type', 'the file is not the kind of file its name says'),
                   'gone': ApiError(404, 'not-found', 'the theme was deleted'),
                   'incomplete': ApiError(400, 'incomplete', 'the upload did not arrive whole')}.get(
                       why, ApiError(500, 'write-failed', 'the file could not be written'))
        store.touch(name)
        be.log.add('api: upload %s/%s to %s (%d bytes)' % (kind, file, name, want))
        self._api_send({'kind': kind, 'file': file, 'size': want}, 201)

    def _recv_checked(self, dest, want, allowed, theme=None):
        """The body to dest while it arrives, checked against its type; '' or bad-type / incomplete / write-failed,
        or gone when the theme was deleted while the file arrived. theme: Store.follow() for a file of a theme; when the
        theme gets another name meanwhile, the file goes there."""
        if theme is None:
            fd, tmp = temp_beside(dest, '.part')
        else:       # not in the theme's folder: an open file there would block a rename while it arrives
            d = os.path.join(self.be.data_dir, 'Install')
            os.makedirs(d, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix='.studio-upload-', suffix='.part', dir=d)
        got = 0
        head = b''
        try:
            with os.fdopen(fd, 'wb') as f:
                while got < want:
                    chunk = self.rfile.read(min(CHUNK, want - got))
                    if not chunk:
                        break
                    if len(head) < 16:
                        head += chunk[:16 - len(head)]
                    f.write(chunk)
                    got += len(chunk)
                f.flush()
                os.fsync(f.fileno())
        except OSError:
            self._drain(want - got)
            self._unlink(tmp)
            return 'write-failed'
        if got != want:
            self._unlink(tmp)
            return 'incomplete'
        if not type_ok(allowed, sniff(head)):
            self._unlink(tmp)
            return 'bad-type'
        with self.store.lock:
            if theme is not None:
                if not self.store.exists(theme[0]):     # deleted meanwhile
                    self._unlink(tmp)
                    return 'gone'
                folder, file = os.path.split(dest)
                dest = os.path.join(self.store.theme_dir_of(theme[0], os.path.basename(folder)), file)
            try:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                replace_retry(tmp, dest)
            except OSError:
                self._unlink(tmp)
                return 'write-failed'
        return ''

    def _asset_path(self, name, kind, file):
        self._theme_arg(name)
        if kind not in KINDS:
            raise ApiError(400, 'invalid-kind', 'kind must be wallpapers, icons or fonts')
        if not upload_name_ok(file) or file.endswith(('.part', '.tmp')):
            raise ApiError(404, 'not-found', 'no such file')
        path = os.path.join(self.store.theme_dir_of(name, kind), file)
        if not os.path.isfile(path):
            raise ApiError(404, 'not-found', 'no such file')
        return path

    def _api_asset_get(self, name, kind, file):
        path = self._asset_path(name, kind, file)
        self._send_ranged(path, mime_of(file), {'Content-Disposition': 'inline'})

    def _api_asset_delete(self, name, kind, file):
        path = self._asset_path(name, kind, file)
        try:
            os.remove(path)
        except OSError:
            raise ApiError(500, 'write-failed', 'the file could not be deleted')
        self.store.touch(name)
        self.be.log.add('api: %s/%s deleted from %s' % (kind, file, name))
        self._api_send({'deleted': file})

    def _api_thumb(self, method, name):
        store = self.store
        want = self._want() if method == 'PUT' else 0
        self._theme_arg(name, want if method == 'PUT' else None)
        if method == 'GET':
            p = store.thumb_file(name)
            if not p:
                raise ApiError(404, 'not-found', 'this theme has no thumbnail')
            return self._send_ranged(p, mime_of(p))
        if method == 'DELETE':
            store.thumb_del(name)
            return self._api_send({'hasThumb': False})
        if want == 0:
            raise ApiError(400, 'empty', 'empty file')
        if want > MAX_THUMB:
            self._refuse_body(want, ApiError(413, 'too-large', 'a thumbnail is 512 KB at most'))
        data = self._body(want)
        if len(data) != want:
            raise ApiError(400, 'incomplete', 'the upload did not arrive whole')
        ext = {'png': 'png', 'jpg': 'jpg', 'webp': 'webp'}.get(sniff(data[:16]))
        if not ext:
            raise ApiError(415, 'bad-type', 'a thumbnail must be a PNG, JPEG or WebP picture')
        if not store.thumb_set(name, ext, data):
            raise ApiError(500, 'write-failed', 'the thumbnail could not be saved')
        self._api_send({'hasThumb': True, 'size': want})

    # -- backup and restore
    def _api_backup(self, q):
        """Every theme with all its files. ?check=1: only what would be missing ([{name, error}]), before the page
        starts the download."""
        store = self.store
        if q.get('check') == '1':
            left = []
            for n in store.theme_names():
                err, _plan = self._backup_plan(n)
                if err and store.exists(n):
                    left.append({'name': n, 'error': err})
            return self._api_send({'themes': len(store.theme_names()), 'left': left})
        tmp = tempfile.TemporaryFile()
        items, done = [], set()
        with tmp:
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_STORED, allowZip64=True) as z:
                while True:     # once more when a theme got another name while the others were packed
                    names = [n for n in store.theme_names() if n not in done]
                    if not names:
                        break
                    for n in names:
                        done.add(n)
                        with store.lock:        # no rename or save in the middle of it
                            item = self._backup_theme(z, n)
                        if item:
                            items.append(item)
                z.writestr('manifest.json', json.dumps({
                    'app': 'PS5 Theme Studio', 'format': 1, 'created': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                    'engine': '%s %s by %s' % (ZT_NAME, ZT_VERSION, ZT_AUTHOR), 'themes': items}, indent=1))
            size = tmp.seek(0, os.SEEK_END)
            tmp.seek(0)
            name = 'ps5-theme-studio-backup-%s.zip' % time.strftime('%Y%m%d-%H%M%S')
            self._begin(200, 'application/zip', size, {'Cache-Control': 'no-store',
                                                       'Content-Disposition': 'attachment; filename="%s"' % name})
            shutil.copyfileobj(tmp, self.wfile, CHUNK)

    def _backup_plan(self, n):
        try:
            return self.store.pack_plan(n, full=True)
        except OSError as e:        # held by another program
            return str(e.strerror or e), None

    def _backup_theme(self, z, n):
        """One theme into the backup -> its line of the manifest, None when it is gone (renamed, deleted)."""
        store = self.store
        err, plan = self._backup_plan(n)
        if err:
            return {'name': n, 'error': err} if store.exists(n) else None
        try:
            inner, size = store.pack_zip(plan)
        except Refuse as e:
            return {'name': n, 'error': str(e)}
        with inner:
            zi = zipfile.ZipInfo(n + '.ztheme', date_time=time.gmtime()[:6])
            zi.compress_type = zipfile.ZIP_STORED
            with z.open(zi, 'w', force_zip64=True) as dst:
                shutil.copyfileobj(inner, dst, CHUNK)
        item = {'name': n, 'file': n + '.ztheme', 'files': len(plan['files']), 'size': size}
        th = store.thumb_file(n)
        if th:
            try:
                with open(th, 'rb') as f:
                    z.writestr('thumbs/' + os.path.basename(th), f.read(MAX_THUMB + 1))
                item['thumb'] = 'thumbs/' + os.path.basename(th)
            except OSError:
                pass
        return item

    def _api_restore(self):
        want = self._want()
        if want == 0 or want > MAX_RESTORE:
            self._refuse_body(want, ApiError(413 if want else 400, 'too-large' if want else 'empty',
                                             'backup too big (8 GB at most)' if want else 'empty file'))
        tmp = self._recv_temp(want, '.studio-restore-')
        try:
            result = self._restore_zip(tmp)
        finally:
            self._unlink(tmp)
        self._api_send(result)

    def _restore_zip(self, path):
        store = self.store
        count = zip_entry_count(path)
        if count < 0:
            raise ApiError(400, 'bad-zip', 'that is not a backup file')
        if count > 2 * MAX_BACKUP_ENTRIES:   # folders count too
            raise ApiError(400, 'bad-zip', 'too many files in this backup')
        try:
            zf = zipfile.ZipFile(path)
            entries = [e for e in zf.infolist() if not e.filename.endswith('/')]
        except ZIP_ERRORS:
            raise ApiError(400, 'bad-zip', 'that is not a backup file')
        with zf:
            if len(entries) > MAX_BACKUP_ENTRIES:
                raise ApiError(400, 'bad-zip', 'too many files in this backup')
            if sum(e.file_size for e in entries) > MAX_RESTORE:
                raise ApiError(413, 'too-large', 'backup too big (8 GB unpacked at most)')
            for e in entries:
                if unsafe_entry_name(e.filename):
                    raise ApiError(400, 'bad-zip', 'unsafe file name in this backup')
            packs = [e for e in entries if '/' not in e.filename and e.filename.endswith('.ztheme')]
            if not packs:
                raise ApiError(400, 'not-a-backup', 'no themes in this file')
            restored, failed, incomplete, names = [], [], [], {}
            budget = Budget(MAX_RESTORE)        # for all themes together: a small file must not fill the disk
            for e in packs:
                stem = e.filename[:-7]
                tmp = ''
                try:
                    if e.file_size > (4 << 30):
                        raise Refuse('theme too big')
                    d = os.path.join(self.be.data_dir, 'Install')
                    os.makedirs(d, exist_ok=True)
                    fd, tmp = tempfile.mkstemp(prefix='.studio-restore-', suffix='.part', dir=d)
                    with os.fdopen(fd, 'wb') as out, zf.open(e) as src:
                        got = 0
                        while True:
                            chunk = src.read(CHUNK)
                            if not chunk:
                                break
                            got += len(chunk)
                            if got > e.file_size:
                                raise Refuse('bigger than the backup says')
                            out.write(chunk)
                    left = []
                    err, theme = store.install_file(tmp, e.filename, '', activate=False, budget=budget, left=left)
                    if err:
                        raise Refuse(err)
                    restored.append(theme)
                    if left:
                        incomplete.append({'theme': theme, 'files': left[:50]})
                    names[stem] = theme
                except (Refuse,) + ZIP_ERRORS as ex:
                    failed.append({'file': e.filename, 'error': str(ex) or 'cannot unpack'})
                finally:
                    if tmp:
                        self._unlink(tmp)
            for e in entries:
                parts = e.filename.split('/')
                if len(parts) != 2 or parts[0] != 'thumbs' or '.' not in parts[1]:
                    continue
                stem, ext = parts[1].rsplit('.', 1)
                if ext not in THUMB_EXTS or stem not in names or e.file_size > MAX_THUMB:
                    continue
                try:
                    with zf.open(e) as src:
                        data = src.read(MAX_THUMB + 1)
                except ZIP_ERRORS:
                    continue
                if len(data) <= MAX_THUMB and sniff(data[:16]) == ext:
                    store.thumb_set(names[stem], ext, data)
        self.be.log.add('api: restore: %d themes restored, %d failed' % (len(restored), len(failed)))
        return {'restored': restored, 'failed': failed, 'incomplete': incomplete}
