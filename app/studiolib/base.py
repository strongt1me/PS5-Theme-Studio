# -*- coding: utf-8 -*-
"""What every part of the server needs: names, limits and the folder of the app.

A part of app/server.py (PS5 Theme Studio, based on ZhiThemes by Zhi, GPL-3.0: see NOTICE and LICENSE)."""
import os
import re

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ZT_NAME = 'ZhiThemes'
ZT_AUTHOR = 'Zhi'
ZT_VERSION = '0.1.1-alpha'
ZT_BUILD = 451
ZT_HOME = 'https://github.com/itsRealZhi/ZhiThemes'
ZT_KOFI = 'https://ko-fi.com/zhi'
FORK_NAME = 'PS5 Theme Studio'

KINDS = ('wallpapers', 'icons', 'fonts')
PERSONAL = ('folders', 'foldersIcon', 'customTileChoice', 'customBgChoice')
PACK_PERSONAL = PERSONAL + ('favorites', 'steamGridKey')
SAFE_ROOTS = ('/system/', '/system_ex/', '/preinst/', '/user/appmeta/', '/user/app/', '/user/data/ZhiThemes/',
              '/data/ZhiThemes/')

MAX_TEXT = 8 << 20          # theme.json / theme text
MAX_BODY = 24 << 20         # small request bodies
MAX_UPLOAD = 2 << 30        # one uploaded file
MAX_ENTRIES = 256           # ZIP entries in a pack (the PS5's rule)
MAX_ASSETS = 64             # files unpacked from one pack (the PS5's rule)
MAX_LOCAL_FILES = 2000      # files of a theme that stays on this PC (import, backup, restore)
MAX_ASSET = 2 << 30         # one unpacked file
MAX_PACK = 4 << 30          # every unpacked file
CHUNK = 256 << 10

IDENT = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')
NAME_CHARS = re.compile(r'^[A-Za-z0-9._-]+$')
WIN_RESERVED = re.compile(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])$', re.I)
