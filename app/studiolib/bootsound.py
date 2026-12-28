# -*- coding: utf-8 -*-
"""The console's start-up sounds through Home Screen Manager (/api/v1/ps5/bootsound). Experimental.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import json
import math
import urllib.parse

from .common import ApiError, Ps5Error
from .home import clean_text
from .net import BodyReader

# ---------------------------------------------------------------------------
# The sound the PS5 plays when it is switched on ("cold": sfx_coldboot.at9) and when it comes back from rest mode
# ("warm": sfx_warmboot.at9), both in /system_ex/vsh_asset. Everything that touches the console happens in the Home
# Screen Manager the Studio builds for its payload (build/homescreen_patches/studio-boot-sound.patch): it converts
# the sound to the console's own format and length, keeps a checked copy of the console's own file before anything is
# written, and puts that copy back byte for byte. This part only passes requests on and gives the answers the
# Studio's form; no sound file is kept on the PC. Nothing else in that folder can be named here.
# ---------------------------------------------------------------------------

BOOT_SOUNDS = ('cold', 'warm')
MAX_BOOT_SOUND = 32 << 20           # Home Screen Manager's own limit for the file that is sent
BOOT_VOLUME = (-12.0, 12.0)         # dB on top of the console's own loudness
BOOT_NAME = 100                     # letters of the file name that is shown
# what Home Screen Manager says about a job, as short words the page has its own sentences for
BOOT_CODES = frozenset((
    'bad-which', 'no-file', 'bad-original', 'cancelled', 'backup-damaged', 'not-audio', 'too-short', 'silent',
    'failed', 'slept', 'encode', 'mismatch', 'no-space', 'backup-failed', 'write-failed', 'readback',
    'rollback-failed', 'busy', 'too-large', 'empty'))
BOOT_WHY = frozenset(('not-at9', 'loops', 'empty', 'length', 'backup-damaged', 'no-file'))
BOOT_NOTES = frozenset(('none', 'already', 'changed'))
BOOT_STEPS = ((0.08, 'read'), (0.15, 'fit'), (0.90, 'convert'), (0.95, 'save'))     # below this fraction: that step


def boot_number(v, lo=0.0, hi=1e12):
    """A number of Home Screen Manager's answer within lo..hi, else 0."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return 0
    return v if lo <= v <= hi else 0


def boot_sound(s):
    """One sound of Home Screen Manager's /api/bootsound in the Studio's form, or None."""
    if not isinstance(s, dict):
        return None
    why = s.get('why_code')
    backup = s.get('backup')
    return {'file': clean_text(s.get('file'), 60), 'available': s.get('available') is True,
            'usable': s.get('usable') is True, 'why': clean_text(s.get('why'), 400),
            'whyCode': why if why in BOOT_WHY else '',
            'custom': s.get('custom') is True, 'changed': s.get('changed') is True, 'broken': s.get('broken') is True,
            'backup': backup if backup in ('ok', 'damaged') else 'none',
            'seconds': boot_number(s.get('seconds'), 0, 3600), 'rate': int(boot_number(s.get('rate'), 0, 1 << 20)),
            'channels': int(boot_number(s.get('channels'), 0, 64)), 'kbps': int(boot_number(s.get('kbps'), 0, 1 << 20)),
            'bytes': int(boot_number(s.get('bytes'), 0, 1 << 30)), 'name': clean_text(s.get('name'), 200),
            'soundSeconds': boot_number(s.get('sound_seconds'), 0, 36000), 'cut': s.get('cut') is True,
            'volumeDb': boot_number(s.get('volume_db'), -60, 60), 'levelDb': boot_number(s.get('level_db'), -200, 60)}


def boot_state(obj):
    """Home Screen Manager's state of the start-up sounds in the Studio's form (Ps5Error when it is not one)."""
    sounds = obj.get('sounds')
    if not isinstance(sounds, dict):
        raise Ps5Error('bad-response', 'that is not an answer of Home Screen Manager')
    out = {}
    for key in BOOT_SOUNDS:
        s = boot_sound(sounds.get(key))
        if s is None:
            raise Ps5Error('bad-response', 'that is not an answer of Home Screen Manager')
        out[key] = s
    lo, hi = boot_number(obj.get('vol_min'), -60, 0), boot_number(obj.get('vol_max'), 0, 60)
    return {'experimental': True, 'volMin': max(lo, BOOT_VOLUME[0]) if lo else BOOT_VOLUME[0],
            'volMax': min(hi, BOOT_VOLUME[1]) if hi else BOOT_VOLUME[1],
            'minSeconds': boot_number(obj.get('min_seconds'), 0, 60) or 0.5,
            'maxUpload': min(int(boot_number(obj.get('max_upload'), 1, MAX_BOOT_SOUND)) or MAX_BOOT_SOUND, MAX_BOOT_SOUND),
            'sounds': out}


def boot_answer(status, data, known=BOOT_CODES):
    """Home Screen Manager's JSON answer {ok, ...} to a start-up sound request: the object. A refusal becomes a
    Ps5Error whose .code is its short word ('' when it has none; 'busy' while another long job runs there)."""
    try:
        obj = json.loads(data.decode('utf-8', 'replace'))
    except (ValueError, RecursionError):
        obj = None
    if not isinstance(obj, dict) or not isinstance(obj.get('ok'), bool):
        if status == 404:
            e = Ps5Error('no-bootsound', 'the Home Screen Manager on the PS5 does not know the start-up sounds yet: '
                                         'the one that comes with this PS5 Theme Studio is needed there')
            e.code = ''
            raise e
        raise Ps5Error('bad-response', 'that is not an answer of Home Screen Manager')
    if not obj['ok']:
        e = Ps5Error('rejected', clean_text(obj.get('error'), 400) or 'Home Screen Manager refused (HTTP %d)' % status)
        code = obj.get('code')
        e.code = code if code in known else {409: 'busy', 413: 'too-large'}.get(status, '')
        raise e
    return obj


def boot_step(fraction):
    return next((name for below, name in BOOT_STEPS if fraction < below), 'write')


def boot_sound_kind(head):
    """'wav' or 'mp3' by the first bytes of a file, else ''."""
    if head[:4] == b'RIFF' and head[8:12] == b'WAVE':
        return 'wav'
    if head[:3] == b'ID3' or (len(head) > 1 and head[0] == 0xff and head[1] & 0xe0 == 0xe0):
        return 'mp3'
    return ''


class BootSoundApi:
    """The power-on and the wake-up sound of the saved PS5 (experimental)."""

    def _api_bootsound(self, method, parts, only, q):
        rest = parts[2:]
        if len(rest) > 1:
            raise ApiError(404, 'not-found', 'no such API route')
        act = rest[0] if rest else ''
        if not act:
            only('GET')
            return self._bs_run(self._bs_state)
        if act == 'upload':
            only('POST')
            return self._bs_upload(q)
        if act == 'job':
            only('GET')
            job = q.get('job', '')
            if not (job.isascii() and job.isdigit() and 0 < len(job) <= 9 and int(job) > 0):
                raise ApiError(400, 'bad-job', 'job: the number the upload answered with')
            return self._bs_run(lambda link: self._bs_job(link, int(job)))
        if act == 'cancel':
            only('POST')
            self._json_body(required=False)
            return self._bs_run(self._bs_cancel)
        if act == 'reset':
            only('POST')
            which = self._json_body().get('which')
            if which not in BOOT_SOUNDS:
                raise ApiError(400, 'bad-which', 'which must be cold (switching on) or warm (back from rest mode)')
            return self._bs_run(lambda link: self._bs_reset(link, which))
        raise ApiError(404, 'not-found', 'no such API route')

    def _bs_fail(self, e, host, port):
        return self._ps5_fail(e, host=host, port=port, code=getattr(e, 'code', ''))

    def _bs_run(self, fn):
        """fn(link to Home Screen Manager) -> the answer; a problem with the console becomes
        {ok: false, reason, message, code, host, port}."""
        be = self.be
        host, _ = be.ps5_target({})
        port = be.hh_port
        try:
            out = fn(be.ps5_link(host, port))
        except Ps5Error as e:
            return self._bs_fail(e, host, port)
        self._api_send(out)

    @staticmethod
    def _bs_call(link, method, path, timeout=30, known=BOOT_CODES):
        status, data = link.request(method, path, size=0, limit=1 << 20, read_timeout=timeout)
        return boot_answer(status, data, known)

    def _bs_state(self, link):
        # first: is that Home Screen Manager at all, and which one
        st = self._hm_call(link, 'GET', '/api/status', limit=1 << 20)
        if not isinstance(st.get('version'), str):
            raise Ps5Error('not-homehider', 'this is not Home Screen Manager')
        out = {'ok': True, 'version': clean_text(st['version'], 40)}
        out.update(boot_state(self._bs_call(link, 'GET', '/api/bootsound')))
        return out

    def _bs_job(self, link, job):
        """How far a job is. Home Screen Manager forgets a job when it restarts ('no-job'): the state then tells."""
        try:
            obj = self._bs_call(link, 'GET', '/api/bulk/job?job=%d' % job)
        except Ps5Error as e:
            if e.reason in ('rejected', 'no-bootsound'):
                gone = Ps5Error('rejected', 'Home Screen Manager does not know this job any more')
                gone.code = 'no-job'
                raise gone
            raise
        i, n = boot_number(obj.get('i'), 0, 1 << 30), boot_number(obj.get('n'), 1, 1 << 30)
        fraction = min(1.0, i / n) if n else 0.0
        out = {'ok': True, 'done': obj.get('done') is True, 'fraction': round(fraction, 3), 'step': boot_step(fraction),
               'elapsed': int(boot_number(obj.get('elapsed'), 0, 1 << 30))}
        if not out['done']:
            return out
        res = obj.get('result')
        res = res if isinstance(res, dict) else {}
        if res.get('ok') is True and res.get('which') in BOOT_SOUNDS:
            out.update(fraction=1.0, step='write', result={'ok': True, 'which': res['which']})
            self.be.log.add('api: start-up sound (%s) written' % res['which'])
            return out
        code = res.get('code')
        code = code if code in BOOT_CODES else 'failed'
        out['result'] = {'ok': False, 'cancelled': code == 'cancelled', 'code': code,
                         'message': clean_text(res.get('error'), 400)}
        self.be.log.add('api: start-up sound not changed (%s)' % code)
        return out

    def _bs_cancel(self, link):
        self._bs_call(link, 'POST', '/api/bootsound/cancel')
        return {'ok': True}

    def _bs_reset(self, link, which):
        obj = self._bs_call(link, 'POST', '/api/bootsound/reset?which=' + which, timeout=60)
        note = obj.get('note_code')
        out = {'ok': True, 'which': which, 'note': clean_text(obj.get('note'), 400),
               'noteCode': note if note in BOOT_NOTES else ''}
        out.update(boot_state(obj))
        self.be.log.add('api: start-up sound (%s) put back%s' % (which, ' (%s)' % out['noteCode'] if out['noteCode'] else ''))
        return out

    def _bs_upload(self, q):
        """A WAV or MP3 sound to Home Screen Manager, passed on while it arrives. It answers with a job number at
        once; the work (converting, saving the console's own sound, writing) is followed with .../job."""
        be = self.be
        want = self._want()
        which = q.get('which', '')
        if which not in BOOT_SOUNDS:
            self._refuse_body(want, ApiError(400, 'bad-which', 'which must be cold (switching on) or warm (back from rest mode)'))
        try:
            volume = float(q.get('volume', '0') or '0')
        except ValueError:
            volume = math.nan
        if not math.isfinite(volume) or not BOOT_VOLUME[0] <= volume <= BOOT_VOLUME[1]:
            self._refuse_body(want, ApiError(400, 'bad-volume', 'volume: -12 to 12 (dB)'))
        name = clean_text(q.get('name', ''), BOOT_NAME).strip() or 'sound'
        if want == 0:
            raise ApiError(400, 'empty', 'the sound file is empty')
        if want > MAX_BOOT_SOUND:
            self._refuse_body(want, ApiError(413, 'too-large', 'a sound file can be 32 MB at most'))
        try:
            host, _ = be.ps5_target({})
        except ApiError as e:
            self._refuse_body(want, e)
        head = self._body(min(want, 4096))
        if len(head) < min(want, 4096):
            self.close_connection = True
            raise ApiError(400, 'incomplete', 'the sound did not arrive whole')
        if not boot_sound_kind(head):
            self._refuse_body(want - len(head), ApiError(400, 'bad-sound', 'the file is not a WAV or MP3 sound'))
        port = be.hh_port
        reader = BodyReader(self.rfile, head, want)
        path = '/api/bootsound/prepare?which=%s&volume=%.1f&name=%s' % (which, volume, urllib.parse.quote(name, safe=''))
        try:
            status, data = be.ps5_link(host, port).request('POST', path, body=reader, size=want, ctype='application/octet-stream',
                                                           timeout=30, read_timeout=120, limit=1 << 16)
            job = boot_answer(status, data).get('job')
            if isinstance(job, bool) or not isinstance(job, int) or job <= 0:
                raise Ps5Error('bad-response', 'that is not an answer of Home Screen Manager')
        except Ps5Error as e:
            if reader.cut:
                self.close_connection = True
                raise ApiError(400, 'incomplete', 'the sound did not arrive whole')
            self._drain(want - reader.taken)
            be.log.add('api: start-up sound (%s) to %s:%d failed: %s' % (which, host, port, e.message))
            return self._bs_fail(e, host, port)
        be.log.add('api: start-up sound (%s, %s, %d bytes) sent to %s:%d' % (which, name, want, host, port))
        self._api_send({'ok': True, 'job': job, 'which': which})
