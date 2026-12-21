# -*- coding: utf-8 -*-
"""What the classic editor shows without a console.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import json

from .theme_text import theme_values

GAMES = [('PPSA19115', 'DAVE THE DIVER'), ('PPSA01474', 'Ratchet & Clank'), ('PPSA99360', 'PS5-ECAM'),
         ('PPSA99000', 'Game 3'), ('PPSA99764', 'Dolphin'), ('PPSA09076', 'DREDGE'), ('PPSA18026', 'Planet Zoo'),
         ('PPSA99008', 'Emulator'), ('PPSA01528', 'Overcooked'), ('PPSA99403', 'NFS Most Wanted'),
         ('PPSA99309', 'Wind Waker'), ('PPSA34015', 'EA FC 27'), ('NPXS40071', 'Game Library')] + \
        [('PPSA%05d' % (50000 + i), 'Extra game %d' % (i + 1)) for i in range(30)]


def games_json():
    items = [{'id': i, 'name': n, 'icon': '/user/app/%s/sce_sys/icon0.png' % i, 'space': 'game'} for i, n in GAMES]
    items.append({'id': 'PPSA77001', 'name': 'YouTube', 'icon': '/user/app/PPSA77001/sce_sys/icon0.png', 'space': 'media'})
    items.append({'id': 'PPSA77002', 'name': 'Netflix', 'icon': '/user/app/PPSA77002/sce_sys/icon0.png', 'space': 'media'})
    return json.dumps(items, ensure_ascii=False, separators=(',', ':'))


def measures(script):
    """"layout" lines as the console writes them (stock Home measured + the theme's fields)."""
    v = {}
    for k, val in theme_values(script):
        try:
            v[k] = float(val)
        except ValueError:
            pass
    g = lambda k: v.get(k, 0)
    dy = g('rowOffsetY') + g('focusSize') - 168
    boxes = {
        ('home', 'tabs'): (84 + g('tabsX'), g('tabsY'), 611, 126, ['tabsX', 'tabsY']),
        ('home', 'search'): (1232 + g('iconsX') - g('clockGap') + g('searchX'), 35 + g('iconsY') + g('searchY'), 104, 56,
                             ['iconsX', 'iconsY', 'clockGap', 'searchX', 'searchY']),
        ('home', 'clock'): (1736 + g('iconsX'), 38 + g('iconsY') + g('clockY'), 100, 50, ['iconsX', 'iconsY', 'clockY']),
        ('home', 'row'): (0, 126 + g('rowOffsetY'), 1920, g('focusSize'), ['rowOffsetY', 'tileSize', 'focusSize']),
        ('hub', 'title'): (172 + g('titleX'), 1549 + dy + g('titleY'), 772, 76, ['titleX', 'titleY']),
        ('hub', 'buttons'): (172 + g('buttonsX'), 1705 + dy + g('buttonsY'), 422, 73, ['buttonsX', 'buttonsY']),
    }
    out = []
    for (app, name), (x, y, w, h, fields) in boxes.items():
        rec = ','.join('%s=%g' % (k, g(k)) for k in fields)
        out.append('js: THEME [%s] layout %s %d %d %d %d window %s' % (app, name, x, y, w, h, rec))
    t, f = g('tileSize'), g('focusSize')
    xs, x = [], 50
    for i in range(14):
        focus = i == 1
        y = 126 + g('rowOffsetY') + (g('focusY') if focus else 0)
        xs.append('%d:%d:%d' % (x + (g('focusX') if focus else 0), y, t))
        x += (f + 17) if focus else (t + 16 if i == 0 else t + 8)
    rec = ','.join('%s=%g' % (k, g(k)) for k in ['rowOffsetY', 'tileSize', 'focusSize', 'focusX', 'focusY'])
    out.append('js: THEME [home] layout tiles 50 126 1920 %d window %s xs=%s' % (t, rec, '/'.join(xs)))
    return out
