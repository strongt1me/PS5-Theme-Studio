#!/usr/bin/env python3
"""The fonts that come with the Studio: studio/assets/fonts/ (files, licences/, fonts.json).

  python -X utf8 tools/build_fonts.py [--source DIR]      needs fontTools (pip install fonttools)

They come from https://github.com/google/fonts at one fixed commit; every file is checked against its SHA-256 below.
Without --source they are downloaded. DIR holds one folder per font, as in that repository: caveat/Caveat[wght].ttf ...

The PS5 draws one cut per file and knows nothing of weight axes, so a variable font becomes two fixed cuts, Regular and
Bold: the payload finds "X-Bold.ttf" next to "X-Regular.ttf" by itself. A font with a Reserved Font Name must not be
offered changed under its name (SIL OFL 1.1, condition 3): those files stay as they are, variable ones too, and show
their default cut.
"""
import argparse
import hashlib
import io
import json
import os
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'studio', 'assets', 'fonts')
COMMIT = 'd50d12f162efc7bde4ce60f64b03949c56c9f317'
SOURCE = 'https://raw.githubusercontent.com/google/fonts/%s/' % COMMIT
OFL, APACHE = 'SIL OFL 1.1', 'Apache 2.0'

# id (folder there), name, group, file there, what is written here, SHA-256 of the file there
#   'cuts' = fixed Regular and Bold cuts; a file name = the unchanged file under this name
FONTS = (
    ('caveat', 'Caveat', 'hand', 'Caveat[wght].ttf', 'cuts', '0bdb6b660482d31531b3945849fba5916b3ef8695da7024a9e6b9ee3c4157988'),
    ('patrickhand', 'Patrick Hand', 'hand', 'PatrickHand-Regular.ttf', 'PatrickHand-Regular.ttf', '0f173b3e6cb6d1af25babf7f0057c5ac4ee11f9992b0469bb817e967ef4ad0fc'),
    ('shadowsintolight', 'Shadows Into Light', 'hand', 'ShadowsIntoLight.ttf', 'ShadowsIntoLight.ttf', '1347863151acdc00fa281daaba1a3543dbce5870b55f9cf7479a15bb84007681'),
    ('indieflower', 'Indie Flower', 'hand', 'IndieFlower-Regular.ttf', 'IndieFlower-Regular.ttf', 'ccc94b22b156e9c5dfe50fd051f01b097600b252c24473e624bb43a143140a94'),
    ('architectsdaughter', 'Architects Daughter', 'hand', 'ArchitectsDaughter-Regular.ttf', 'ArchitectsDaughter-Regular.ttf', '6159718a08898e34bc1cb7354086141a5f9a70b73e54dbec27ead0d59a697359'),
    ('permanentmarker', 'Permanent Marker', 'hand', 'PermanentMarker-Regular.ttf', 'PermanentMarker-Regular.ttf', '28f82c8a7943cb8e9d599f8554da1d4fc75dbcf69b9885ad6c0611d20c6946c5'),
    ('orbitron', 'Orbitron', 'game', 'Orbitron[wght].ttf', 'Orbitron.ttf', 'f42db2dd16e642258e35782916eceb1dcdbea06fb958d77ad71dc5963587e8fd'),
    ('audiowide', 'Audiowide', 'game', 'Audiowide-Regular.ttf', 'Audiowide-Regular.ttf', 'c7c0f2b0f6fad8c623e31772ce79f94a4edb9321ffce9fce978ea892d20ae730'),
    ('oxanium', 'Oxanium', 'game', 'Oxanium[wght].ttf', 'cuts', '2ce01d946e1e1ffc8d7eecfffbda8623bedd63eaf811a20488c4b69af45babb0'),
    ('rajdhani', 'Rajdhani', 'game', 'Rajdhani-Regular.ttf', 'Rajdhani-Regular.ttf', '6e1fc228a8318251a6e569502ec57bac1e4656c582f92f59ccecc4688e039b98'),
    ('pressstart2p', 'Press Start 2P', 'game', 'PressStart2P-Regular.ttf', 'PressStart2P-Regular.ttf', '034c77f1f05ec89421e4a63f0e3a4ca1ecf852cc6d2bf611f126f275728e017d'),
    ('vt323', 'VT323', 'game', 'VT323-Regular.ttf', 'VT323-Regular.ttf', 'cf4de751ada78ceac033dbe16a687742939995b77bc2a052ae17a4957958594d'),
    ('montserrat', 'Montserrat', 'clean', 'Montserrat[wght].ttf', 'cuts', '0f7b311b2f3279e4eef9b2f968bcdbab6e28f4daeb1f049f4f278a902bcd82f7'),
    ('poppins', 'Poppins', 'clean', 'Poppins-Regular.ttf', 'Poppins-Regular.ttf', '7e65201e9b79159e2300267cc885e16c8dcef2424cdfa09a29bfb0980a94a7ba'),
    ('nunito', 'Nunito', 'clean', 'Nunito[wght].ttf', 'cuts', 'bb55a5ca5c2042335b3991af27c4d0705d0ef41cac6164ac737fd8f2a1e85207'),
    ('quicksand', 'Quicksand', 'clean', 'Quicksand[wght].ttf', 'Quicksand.ttf', '39c9b64223561f56aaff6062a6f04063c4fc86809ad6768722c06614d977e1cc'),
    ('comfortaa', 'Comfortaa', 'clean', 'Comfortaa[wght].ttf', 'Comfortaa.ttf', '0fc3f45dc48b614db9c39181502544b37217ecbf8bee2fb35886992bc96c5bd3'),
    ('barlow', 'Barlow', 'clean', 'Barlow-Regular.ttf', 'Barlow-Regular.ttf', '95aa02c7c43096e0dd44d787ba6216864a67157e402adab59b35572e0c1577ea'),
    ('bebasneue', 'Bebas Neue', 'show', 'BebasNeue-Regular.ttf', 'BebasNeue-Regular.ttf', '08e4623805102d819f58601e46e345648846075e363b2ceb23313c2d1c83ec73'),
    ('bangers', 'Bangers', 'show', 'Bangers-Regular.ttf', 'Bangers-Regular.ttf', '4160a7311de9342674cce9160cde9fcbb30f48190397d86ff1b70b455af65824'),
    ('righteous', 'Righteous', 'show', 'Righteous-Regular.ttf', 'Righteous-Regular.ttf', '2ffb3fe5c27d7e6571210b800448c4e234e651b46c6b4426c1bb567e5341348a'),
    ('lobster', 'Lobster', 'show', 'Lobster-Regular.ttf', 'Lobster-Regular.ttf', 'd6568e697fd50cedc0be04d8aae4127fe95add607e7bff954ca88604be80c205'),
    ('cinzel', 'Cinzel', 'show', 'Cinzel[wght].ttf', 'cuts', 'f4d83d34d1f6c741193e4acf4b3dff9531e5a67b6aa65228d00a7db72a4e0f34'),
    ('creepster', 'Creepster', 'show', 'Creepster-Regular.ttf', 'Creepster-Regular.ttf', '402aeb734586c74aecd3dbdc454589b1fb12e2e1c71f782fd019ae68066d9f44'),
)


def fixed_cut(data, name, weight):
    """One weight of a variable font as a font of its own, named "<name>" Regular / Bold."""
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    font = TTFont(io.BytesIO(data), recalcTimestamp=False)
    font = instancer.instantiateVariableFont(font, {'wght': weight})
    style = {400: 'Regular', 700: 'Bold'}[weight]
    table = font['name']
    for rec in list(table.names):
        if rec.nameID in (16, 17, 21, 22, 25) or rec.nameID > 255:
            table.names.remove(rec)
    full = name if weight == 400 else name + ' Bold'
    for nid, text in ((1, name), (2, style), (3, 'PS5ThemeStudio;%s-%s' % (name.replace(' ', ''), style)), (4, full),
                      (6, '%s-%s' % (name.replace(' ', ''), style))):
        for rec in [r for r in table.names if r.nameID == nid]:
            table.names.remove(rec)
        table.setName(text, nid, 3, 1, 0x409)
    if 'STAT' in font:
        del font['STAT']
    os2, head = font['OS/2'], font['head']
    os2.usWeightClass = weight
    os2.fsSelection = (os2.fsSelection & ~0x61) | (0x20 if weight == 700 else 0x40)     # bold / regular, not italic
    head.macStyle = 1 if weight == 700 else 0
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def names_of(data):
    from fontTools.ttLib import TTFont
    font = TTFont(io.BytesIO(data))
    return {n: font['name'].getDebugName(n) or '' for n in (0, 1, 4, 13, 14)}, 'fvar' in font, font['OS/2'].usWeightClass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--source', help='folder with the files of the repository (default: download them)')
    args = ap.parse_args(argv)

    def fetch(folder, name):
        if args.source:
            with open(os.path.join(args.source, folder.split('/')[1], name), 'rb') as f:
                return f.read()
        with urllib.request.urlopen(SOURCE + folder + '/' + urllib.parse.quote(name), timeout=60) as r:
            return r.read()

    os.makedirs(os.path.join(OUT, 'licenses'), exist_ok=True)
    out, total, bad = [], 0, 0
    for fid, name, group, there, how, digest in FONTS:
        licence = APACHE if fid == 'permanentmarker' else OFL
        folder = ('apache/' if licence == APACHE else 'ofl/') + fid
        data = fetch(folder, there)
        got = hashlib.sha256(data).hexdigest()
        if got != digest:
            print("%s: SHA-256 is %s, expected %s" % (there, got, digest or '(none yet)'))
            bad += 1
            continue
        text = fetch(folder, 'LICENSE.txt' if licence == APACHE else 'OFL.txt')
        reserved = b'reserved font name' in text.split(b'This Font Software is licensed')[0].lower()
        stem = name.replace(' ', '')
        if how == 'cuts':
            if reserved:
                raise SystemExit('%s has a Reserved Font Name: no changed file under this name' % name)
            files = [('%s-Regular.ttf' % stem, fixed_cut(data, name, 400)), ('%s-Bold.ttf' % stem, fixed_cut(data, name, 700))]
        else:
            files = [(how, data)]
        entry = {'id': fid, 'name': name, 'group': group, 'license': licence, 'files': []}
        for fname, blob in files:
            names, variable, weight = names_of(blob)
            if not names[0] or not (names[13] or names[14]):
                print('%s: the file itself does not name its copyright and licence' % fname)
            if variable:
                entry['weight'] = weight      # the cut the PS5 shows: the preview has to show the same one
            with open(os.path.join(OUT, fname), 'wb') as f:
                f.write(blob)
            entry['files'].append({'file': fname, 'size': len(blob), 'sha256': hashlib.sha256(blob).hexdigest()})
            total += len(blob)
        with open(os.path.join(OUT, 'licenses', fid + '.txt'), 'wb') as f:
            f.write(text.replace(b'\r\n', b'\n'))
        out.append(entry)
    if bad:
        return 1
    with open(os.path.join(OUT, 'fonts.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'source': 'https://github.com/google/fonts', 'commit': COMMIT, 'fonts': out}, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print('%d fonts, %d files, %d KB -> %s' % (len(out), sum(len(e['files']) for e in out), total // 1024, OUT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
