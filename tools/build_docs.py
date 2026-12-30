#!/usr/bin/env python3
"""Builds the user guides of PS5 Theme Studio: the quick start guide, the user manual and the FAQ, in
every language the Studio speaks (German, English, Spanish, French, Italian), each as one self-contained
HTML file and as a PDF (A4, printed by Microsoft Edge or Chrome without a window).

  python tools/build_docs.py            release/docs/<VERSION>/: a PDF and an HTML file per guide and
                                        language, index.html and PS5-Theme-Studio-<VERSION>-Docs-HTML.zip
  python tools/build_docs.py --check    only checks the sources (all languages, pictures, marks)
  python tools/build_docs.py --draft    builds although the guides were not reviewed for this version
                                        (the cover says DRAFT)
  python tools/build_docs.py --no-pdf   the HTML files only
  python tools/build_docs.py --browser "C:\\...\\msedge.exe"

The sources are in docs/manual/: <lang>/<doc>.html (the text), style.css, manual.json and the
screenshots in img/<lang>/*.webp with img/marks.json (node tools/docs_shots.mjs takes them again).

Every release: read the guides against CHANGELOG.md, change what changed in every language (and retake
the screenshots when the Studio looks different), then set "reviewed_for" in docs/manual/manual.json to
the new version. This tool and tools/make_release_zip.py refuse guides not reviewed for VERSION, and
guides missing a language the Studio offers (studio/js/i18n.js). Before it prints a PDF it lays every guide
out in the browser and stops when something is cut off or runs into the page margin.

In the text, {{version}}, {{date}}, {{elf}}, {{zip}}, {{ip}}, {{base}} and {{logo}} are filled in, and
<figure class="shot" data-shot="NAME" data-marks="a b c"> becomes the screenshot img/<lang>/NAME.webp
with the numbered marks a, b, c (their places are in img/marks.json).
"""
import argparse
import base64
import concurrent.futures
import datetime
import hashlib
import html
import http.server
import io
import json
import logging
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def shown(path):
    """path as printed: relative to the repository, or as it is when it is on another drive (Windows)"""
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


sys.path.insert(0, os.path.join(ROOT, "build"))
import studio_release as rel  # noqa: E402

DOCS = os.path.join(ROOT, "docs", "manual")
IMG = os.path.join(DOCS, "img")
OUT_BASE = os.path.join(ROOT, "release", "docs")
EXAMPLE_IP = "192.168.0.50"  # the screenshots show this address for the PS5 (tools/docs_shots.mjs)
NAME = "PS5-Theme-Studio-%s-%s"  # version, the doc's file name
STAMP = "built.json"  # next to the PDFs: what they were built from (tools/make_release_zip.py checks it)
SOURCES = ("docs/manual", "tools/build_docs.py")  # what the guides are made of
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "/usr/bin/microsoft-edge", "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
REPO_URL = "https://github.com/%s" % rel.REPO
PLACEHOLDERS = ("version", "date", "elf", "zip", "ip", "logo", "base")

FRAME = {
    "de": {
        "toc": "Inhalt", "by": "von strongt1me", "version": "Version %s", "date": "Stand: %s", "draft": "ENTWURF",
        "based": "Geänderte Version von ZhiThemes von Zhi (GPL-3.0)", "native": "Deutsch",
        "index": "Anleitungen", "pdf": "PDF", "html": "Im Browser lesen",
        "colophon": """
<h2>Über diese Anleitung</h2>
<p>Diese Anleitung gehört zu <b>PS5 Theme Studio {version}</b> von strongt1me ({date}) und wird mit jeder neuen
Version angepasst. Die aktuelle Fassung liegt jedem Release bei:
<a href="{repo}/releases/latest">{repo_short}/releases/latest</a>.</p>
<p>Die Screenshots zeigen das Studio mit Beispieldaten. Die Adresse <code>{ip}</code> steht für die Adresse deiner PS5.
Die Abbildungen der PS5-Menüs sind vereinfacht.</p>
<h3>Credits</h3>
<div class="credits">
<div><b>ZhiThemes von Zhi</b>Theme-Engine, Payload und das <code>.ztheme</code>-Format (GPL-3.0, mit der Namensnennung aus NOTICE). Zhi unterstützen: ko-fi.com/zhi</div>
<div><b>OnionHEN von aydencharles</b>ShellUI-Injektion und Hooking, auf denen die Payload aufbaut (GPL-3.0)</div>
<div><b>AniketosHEN von xS3Cx</b>Video-Hintergrund, Partikel, eigene Schrift und mehr, mit Namensnennung übernommen (GPL-3.0)</div>
<div><b>Home Screen Manager von lazyboy6791</b>Kacheln ausblenden, umbenennen und sortieren; Nachfolger von Home Hider von Euphoric-Dev, steckt in der Payload (GPL-3.0)</div>
<div><b>LiveShell von ZiZc3</b>Der Live-Hintergrund; steckt in der Payload, aus dem Quelltext gebaut (GPL-3.0)</div>
<div><b>ps5-payload-sdk von John Törnblom</b>Die Toolchain, mit der die Payload gebaut wird (GPL-3.0)</div>
<div><b>SteamGridDB</b>Die optionale Artwork-Suche für Cover (mit deinem eigenen API-Schlüssel)</div>
<div><b>strongt1me</b>Studio, Live-Vorschau, lokaler Server, Werkzeuge und diese Anleitung</div>
</div>
<p class="small">PS5 Theme Studio ist eine geänderte Version von ZhiThemes und nicht das Original; der Autor von ZhiThemes
unterstützt diese Version nicht. Was geändert wurde, steht in MODIFICATIONS.md. Lizenz: GPL-3.0 (LICENSE und NOTICE im
Repository). Nicht mit Sony Interactive Entertainment verbunden und nicht von Sony unterstützt. „PlayStation“ und „PS5“
sind Marken ihrer Inhaber. Die Nutzung erfolgt auf eigene Gefahr.</p>
""",
    },
    "en": {
        "toc": "Contents", "by": "by strongt1me", "version": "Version %s", "date": "As of %s", "draft": "DRAFT",
        "based": "Modified version of ZhiThemes by Zhi (GPL-3.0)", "native": "English",
        "index": "Guides", "pdf": "PDF", "html": "Read in the browser",
        "colophon": """
<h2>About this guide</h2>
<p>This guide belongs to <b>PS5 Theme Studio {version}</b> by strongt1me ({date}) and is updated with every new
version. The current edition comes with every release:
<a href="{repo}/releases/latest">{repo_short}/releases/latest</a>.</p>
<p>The screenshots show the Studio with sample data. The address <code>{ip}</code> stands for your PS5's address.
The drawings of the PS5 menus are simplified.</p>
<h3>Credits</h3>
<div class="credits">
<div><b>ZhiThemes by Zhi</b>Theme engine, payload and the <code>.ztheme</code> format (GPL-3.0, with the attribution term in NOTICE). Support Zhi: ko-fi.com/zhi</div>
<div><b>OnionHEN by aydencharles</b>ShellUI injection and hooking the payload builds on (GPL-3.0)</div>
<div><b>AniketosHEN by xS3Cx</b>Video wallpaper, particles, custom font and more, adapted with credit (GPL-3.0)</div>
<div><b>Home Screen Manager by lazyboy6791</b>Hiding, renaming and ordering tiles; the successor of Home Hider by Euphoric-Dev, inside the payload (GPL-3.0)</div>
<div><b>LiveShell by ZiZc3</b>The live wallpaper; inside the payload, built from source (GPL-3.0)</div>
<div><b>ps5-payload-sdk by John Törnblom</b>The toolchain the payload is built with (GPL-3.0)</div>
<div><b>SteamGridDB</b>The optional artwork search for covers (with your own API key)</div>
<div><b>strongt1me</b>Studio, live preview, local server, tools and this guide</div>
</div>
<p class="small">PS5 Theme Studio is a modified version of ZhiThemes and not the original; the author of ZhiThemes
does not endorse it. What was changed is listed in MODIFICATIONS.md. Licence: GPL-3.0 (LICENSE and NOTICE in the
repository). Not affiliated with or endorsed by Sony Interactive Entertainment. "PlayStation" and "PS5" are
trademarks of their owners. Use at your own risk.</p>
""",
    },
    "es": {
        "toc": "Índice", "by": "de strongt1me", "version": "Versión %s", "date": "Actualizado: %s", "draft": "BORRADOR",
        "based": "Versión modificada de ZhiThemes de Zhi (GPL-3.0)", "native": "Español",
        "index": "Guías", "pdf": "PDF", "html": "Leer en el navegador",
        "colophon": """
<h2>Acerca de esta guía</h2>
<p>Esta guía corresponde a <b>PS5 Theme Studio {version}</b> de strongt1me ({date}) y se actualiza con cada nueva
versión. La edición actual se incluye en cada release:
<a href="{repo}/releases/latest">{repo_short}/releases/latest</a>.</p>
<p>Las capturas muestran el Studio con datos de ejemplo. La dirección <code>{ip}</code> representa la dirección de tu PS5.
Las ilustraciones de los menús de la PS5 están simplificadas.</p>
<h3>Créditos</h3>
<div class="credits">
<div><b>ZhiThemes de Zhi</b>Motor de temas, payload y el formato <code>.ztheme</code> (GPL-3.0, con la cláusula de atribución de NOTICE). Apoya a Zhi: ko-fi.com/zhi</div>
<div><b>OnionHEN de aydencharles</b>Inyección en ShellUI y hooking, la base del payload (GPL-3.0)</div>
<div><b>AniketosHEN de xS3Cx</b>Fondo de vídeo, partículas, fuente propia y más, adaptado con atribución (GPL-3.0)</div>
<div><b>Home Screen Manager de lazyboy6791</b>Ocultar, renombrar y ordenar los mosaicos; sucesor de Home Hider de Euphoric-Dev, incluido en el payload (GPL-3.0)</div>
<div><b>LiveShell de ZiZc3</b>El fondo animado; incluido en el payload, compilado a partir del código fuente (GPL-3.0)</div>
<div><b>ps5-payload-sdk de John Törnblom</b>La toolchain con la que se compila el payload (GPL-3.0)</div>
<div><b>SteamGridDB</b>La búsqueda opcional de ilustraciones para las carátulas (con tu propia clave de API)</div>
<div><b>strongt1me</b>Studio, vista previa en directo, servidor local, herramientas y esta guía</div>
</div>
<p class="small">PS5 Theme Studio es una versión modificada de ZhiThemes y no el original; el autor de ZhiThemes no la
respalda. Los cambios figuran en MODIFICATIONS.md. Licencia: GPL-3.0 (LICENSE y NOTICE en el repositorio). Sin relación
con Sony Interactive Entertainment ni respaldado por Sony. «PlayStation» y «PS5» son marcas de sus respectivos
propietarios. Úsalo bajo tu propia responsabilidad.</p>
""",
    },
    "fr": {
        "toc": "Sommaire", "by": "par strongt1me", "version": "Version %s", "date": "Mise à jour : %s", "draft": "BROUILLON",
        "based": "Version modifiée de ZhiThemes par Zhi (GPL-3.0)", "native": "Français",
        "index": "Guides", "pdf": "PDF", "html": "Lire dans le navigateur",
        "colophon": """
<h2>À propos de ce guide</h2>
<p>Ce guide accompagne <b>PS5 Theme Studio {version}</b> de strongt1me ({date}) et il est mis à jour à chaque nouvelle
version. L’édition actuelle est jointe à chaque release :
<a href="{repo}/releases/latest">{repo_short}/releases/latest</a>.</p>
<p>Les captures d’écran montrent le Studio avec des données d’exemple. L’adresse <code>{ip}</code> représente l’adresse
de votre PS5. Les illustrations des menus de la PS5 sont simplifiées.</p>
<h3>Crédits</h3>
<div class="credits">
<div><b>ZhiThemes par Zhi</b>Moteur de thèmes, payload et format <code>.ztheme</code> (GPL-3.0, avec la mention d’attribution de NOTICE). Soutenir Zhi : ko-fi.com/zhi</div>
<div><b>OnionHEN par aydencharles</b>Injection dans ShellUI et hooking, sur lesquels repose la payload (GPL-3.0)</div>
<div><b>AniketosHEN par xS3Cx</b>Fond d’écran vidéo, particules, police personnalisée et plus, repris avec mention (GPL-3.0)</div>
<div><b>Home Screen Manager par lazyboy6791</b>Masquer, renommer et trier les vignettes ; successeur de Home Hider d’Euphoric-Dev, intégré à la payload (GPL-3.0)</div>
<div><b>LiveShell par ZiZc3</b>Le fond d’écran animé ; intégré à la payload, compilé à partir du code source (GPL-3.0)</div>
<div><b>ps5-payload-sdk par John Törnblom</b>La chaîne d’outils qui compile la payload (GPL-3.0)</div>
<div><b>SteamGridDB</b>La recherche facultative d’illustrations pour les jaquettes (avec votre propre clé API)</div>
<div><b>strongt1me</b>Studio, aperçu en direct, serveur local, outils et ce guide</div>
</div>
<p class="small">PS5 Theme Studio est une version modifiée de ZhiThemes et non l’original ; l’auteur de ZhiThemes ne
la soutient pas. Les modifications sont listées dans MODIFICATIONS.md. Licence : GPL-3.0 (LICENSE et NOTICE dans le
dépôt). Sans lien avec Sony Interactive Entertainment et non approuvé par Sony. « PlayStation » et « PS5 »
sont des marques de leurs propriétaires. Utilisation à vos propres risques.</p>
""",
    },
    "it": {
        "toc": "Indice", "by": "di strongt1me", "version": "Versione %s", "date": "Aggiornata al %s", "draft": "BOZZA",
        "based": "Versione modificata di ZhiThemes di Zhi (GPL-3.0)", "native": "Italiano",
        "index": "Guide", "pdf": "PDF", "html": "Leggi nel browser",
        "colophon": """
<h2>Informazioni su questa guida</h2>
<p>Questa guida accompagna <b>PS5 Theme Studio {version}</b> di strongt1me ({date}) e viene aggiornata a ogni nuova
versione. L’edizione attuale è allegata a ogni release:
<a href="{repo}/releases/latest">{repo_short}/releases/latest</a>.</p>
<p>Gli screenshot mostrano lo Studio con dati di esempio. L’indirizzo <code>{ip}</code> sta per l’indirizzo della tua PS5.
Le illustrazioni dei menu della PS5 sono semplificate.</p>
<h3>Riconoscimenti</h3>
<div class="credits">
<div><b>ZhiThemes di Zhi</b>Motore dei temi, payload e formato <code>.ztheme</code> (GPL-3.0, con la clausola di attribuzione di NOTICE). Sostieni Zhi: ko-fi.com/zhi</div>
<div><b>OnionHEN di aydencharles</b>Iniezione in ShellUI e hooking su cui si basa il payload (GPL-3.0)</div>
<div><b>AniketosHEN di xS3Cx</b>Sfondo video, particelle, carattere personalizzato e altro, ripresi con attribuzione (GPL-3.0)</div>
<div><b>Home Screen Manager di lazyboy6791</b>Nascondere, rinominare e ordinare i riquadri; successore di Home Hider di Euphoric-Dev, incluso nel payload (GPL-3.0)</div>
<div><b>LiveShell di ZiZc3</b>Lo sfondo animato; incluso nel payload, compilato dal codice sorgente (GPL-3.0)</div>
<div><b>ps5-payload-sdk di John Törnblom</b>La toolchain con cui viene compilato il payload (GPL-3.0)</div>
<div><b>SteamGridDB</b>La ricerca facoltativa di immagini per le copertine (con la tua chiave API)</div>
<div><b>strongt1me</b>Studio, anteprima in tempo reale, server locale, strumenti e questa guida</div>
</div>
<p class="small">PS5 Theme Studio è una versione modificata di ZhiThemes e non l’originale; l’autore di ZhiThemes non la
supporta. Le modifiche sono elencate in MODIFICATIONS.md. Licenza: GPL-3.0 (LICENSE e NOTICE nel repository). Non
affiliato a Sony Interactive Entertainment né approvato da Sony. «PlayStation» e «PS5» sono marchi dei rispettivi
proprietari. Uso a proprio rischio.</p>
""",
    },
}
MONTHS = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"),
    "es": ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
           "noviembre", "diciembre"),
    "fr": ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
           "novembre", "décembre"),
    "it": ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
           "novembre", "dicembre"),
}


class Problem(Exception):
    pass


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load_meta():
    meta = json.loads(read(os.path.join(DOCS, "manual.json")))
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(meta.get("reviewed_for", ""))):
        raise Problem("docs/manual/manual.json: \"reviewed_for\" must be a version like 1.0.5")
    return meta


def load_marks():
    path = os.path.join(IMG, "marks.json")
    return json.loads(read(path)) if os.path.isfile(path) else {}


def release_date(version):
    """The date of the version's entry in CHANGELOG.md (so a rebuild gives the same text), else today."""
    m = re.search(r"^## %s\s+[\u2013-]\s+(\d{4})-(\d{2})-(\d{2})" % re.escape(version),
                  read(os.path.join(ROOT, "CHANGELOG.md")), re.M)
    return datetime.date(*map(int, m.groups())) if m else datetime.date.today()


def fmt_date(d, lang):
    if lang == "de":
        return "%02d.%02d.%d" % (d.day, d.month, d.year)
    month = MONTHS[lang][d.month - 1]
    if lang == "es":
        return "%d de %s de %d" % (d.day, month, d.year)
    if lang == "fr" and d.day == 1:
        return "1er %s %d" % (month, d.year)
    return "%d %s %d" % (d.day, month, d.year)


def app_languages():
    """The languages the Studio offers (LANGS in studio/js/i18n.js): the guides must exist in each of them."""
    m = re.search(r"\bconst LANGS\s*=\s*\[(.*?)\];", read(os.path.join(ROOT, "studio", "js", "i18n.js")), re.S)
    codes = re.findall(r"code:\s*['\"]([\w-]+)['\"]", m.group(1)) if m else []
    if not codes:
        raise Problem("studio/js/i18n.js: the list of languages (LANGS) was not found; update app_languages() in "
                      "tools/build_docs.py")
    return codes


def source_ids(ref="HEAD"):
    """The git ids of the guides' sources at ref, or None outside a git checkout."""
    try:
        out = subprocess.run(["git", "-C", ROOT, "rev-parse"] + ["%s:%s" % (ref, s) for s in SOURCES],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.decode("ascii").split()


def sources_changed():
    """True when the guides' sources have changes that are not committed (or git is missing)."""
    try:
        out = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--"] + list(SOURCES),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return True
    return bool(out.strip())


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def slug(text):
    text = re.sub(r"<[^>]+>", "", html.unescape(text)).lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("œ", "oe")):
        text = text.replace(a, b)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))  # é -> e, ñ -> n
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60] or "x"


def strip_tags(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(text))).strip()


def logo_svg():
    svg = read(os.path.join(ROOT, "studio", "assets", "logo.svg"))
    return re.sub(r"\s*\n\s*", "", svg).replace('id="a"', 'id="lga"').replace("url(#a)", "url(#lga)") \
        .replace('id="b"', 'id="lgb"').replace("url(#b)", "url(#lgb)")


def picture(lang, shot):
    path = os.path.join(IMG, lang, shot + ".webp")
    if not os.path.isfile(path):
        raise Problem("missing screenshot %s (node tools/docs_shots.mjs takes them)" % shown(path))
    with open(path, "rb") as f:
        return "data:image/webp;base64," + base64.b64encode(f.read()).decode("ascii")


FIGURE = re.compile(r'<figure class="shot([^"]*)" data-shot="([\w-]+)"((?:\s+data-[\w-]+="[^"]*")*)\s*>(.*?)</figure>', re.S)
ATTR = re.compile(r'data-([\w-]+)="([^"]*)"')


def mark_list(value):
    """data-marks="name name:r ...": the marks in order; ":r" puts the number at the right edge of its target
    (for a field whose left edge is crowded), otherwise it sits in a region's corner or at a small target's left edge."""
    out = []
    for item in value.split():
        mid, _, pos = item.partition(":")
        if pos not in ("", "r"):
            raise Problem("unknown mark position %r in %r (use :r or nothing)" % (pos, item))
        out.append((mid, pos))
    return out


def figures(text, lang, marks):
    def one(m):
        extra, shot, attrs, inner = m.group(1), m.group(2), dict(ATTR.findall(m.group(3))), m.group(4)
        info = marks.get(lang, {}).get(shot)
        wanted = mark_list(attrs.get("marks", ""))
        layers = []
        for i, (mid, pos) in enumerate(wanted, 1):
            box = (info or {}).get("marks", {}).get(mid)
            if not box:
                raise Problem("%s: screenshot %s has no mark %r (img/marks.json)" % (lang, shot, mid))
            x, y, w, h = box
            layers.append('<span class="box-mark" style="left:%.2f%%;top:%.2f%%;width:%.2f%%;height:%.2f%%"></span>' % (x, y, w, h))
            if pos == "r":
                layers.append('<span class="mark edge-r" style="--x:%.2f%%;--y:%.2f%%">%d</span>' % (x + w, y + h / 2, i))
            elif w < 14 and h < 9:  # a button or a field: the mark at its left edge, not on its text
                layers.append('<span class="mark edge" style="--x:%.2f%%;--y:%.2f%%">%d</span>' % (x, y + h / 2, i))
            else:  # a region: the mark inside its top left corner
                layers.append('<span class="mark" style="--x:%.2f%%;--y:%.2f%%">%d</span>' % (x, y, i))
        size = ' width="%d" height="%d"' % (info["w"], info["h"]) if info and info.get("w") else ""
        cap = re.search(r"<figcaption>(.*?)</figcaption>", inner, re.S)
        alt = html.escape(strip_tags(cap.group(1)) if cap else shot, quote=True)
        style = ' style="--w:%s%%"' % attrs["width"] if attrs.get("width") else ""
        return ('<figure class="shot%s"%s><div class="frame"><img src="%s" alt="%s"%s loading="eager">%s</div>%s</figure>'
                % (extra, style, picture(lang, shot), alt, size, "".join(layers), inner))
    return FIGURE.sub(one, text)


def headings(text, doc_id):
    """Numbers and ids for the headings; returns the text and the table of contents [(h2, id, [(h3, id)])]."""
    toc = []
    numbered = doc_id == "manual"
    out, pos, n2, n3 = [], 0, 0, 0
    for m in re.finditer(r"<(h2|h3)( id=\"[^\"]*\")?>(.*?)</\1>", text, re.S):
        tag, given, title = m.group(1), m.group(2), m.group(3)
        out.append(text[pos:m.start()])
        pos = m.end()
        if tag == "h2":
            n2, n3 = n2 + 1, 0
            hid = given[5:-1] if given else slug(title)
            num = '<span class="num">%d</span> ' % n2 if numbered else ""
            toc.append([title, hid, [], n2])
            out.append('<h2 id="%s">%s%s</h2>' % (hid, num, title))
        else:
            n3 += 1
            hid = given[5:-1] if given else (toc[-1][1] if toc else "s") + "-" + slug(title)
            num = '<span class="num">%d.%d</span>' % (n2, n3) if numbered and toc else ""
            if toc:
                toc[-1][2].append((title, hid))
            out.append('<h3 id="%s">%s%s</h3>' % (hid, num, title))
    out.append(text[pos:])
    return "".join(out), toc


def toc_html(toc, doc_id, lang):
    if doc_id == "quickstart" or not toc:
        return ""
    items = []
    for title, hid, subs, n in toc:
        num = '<span class="num">%d</span>' % n if doc_id == "manual" else ""
        sub = "".join('<li><a href="#%s">%s</a></li>' % (sid, strip_tags(st)) for st, sid in subs)
        items.append('<li><a href="#%s">%s%s</a>%s</li>' % (hid, num, strip_tags(title), "<ol>%s</ol>" % sub if sub else ""))
    return '<nav class="toc"><h2>%s</h2><ol>%s</ol></nav>' % (FRAME[lang]["toc"], "".join(items))


def fill(text, values):
    def one(m):
        key = m.group(1)
        if key not in values:
            raise Problem("unknown placeholder {{%s}}" % key)
        return values[key]
    return re.sub(r"\{\{(\w+)\}\}", one, text)


def build_html(doc, lang, meta, marks, version, date, draft):
    f = FRAME[lang]
    d = doc[lang]
    values = {"version": version, "date": fmt_date(date, lang), "elf": rel.ASSET % version,
              "zip": "PS5-Theme-Studio-%s.zip" % version, "ip": EXAMPLE_IP, "logo": logo_svg(), "base": rel.BASE_VERSION}
    body = fill(read(os.path.join(DOCS, lang, doc["id"] + ".html")), values)
    body = figures(body, lang, marks)
    body, toc = headings(body, doc["id"])
    css = read(os.path.join(DOCS, "style.css"))
    footer = "PS5 Theme Studio %s \u00b7 %s" % (version, d["title"])
    other = [x for x in meta["languages"] if x != lang]
    langbar = "".join('<a href="%s.html" lang="%s">%s</a>' % (NAME % (version, doc[o]["file"]), o, FRAME[o]["native"])
                      for o in other)
    pills = ['<span class="pill v">%s</span>' % (f["version"] % version), '<span class="pill">%s</span>' % (f["date"] % values["date"])]
    if draft:
        pills.append('<span class="pill draft">%s</span>' % f["draft"])
    hero = '<div class="hero"><img src="%s" alt=""></div>' % picture(lang, doc["hero"]) if doc.get("hero") else ""
    colophon = f["colophon"].format(version=version, date=values["date"], repo=REPO_URL,
                                    repo_short=REPO_URL.replace("https://", ""), ip=EXAMPLE_IP)
    return """<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} \u2013 PS5 Theme Studio {version}</title>
<meta name="author" content="strongt1me">
<meta name="description" content="{sub}">
<style>{css}</style>
<style>@page {{ @bottom-left {{ content: "{footer}"; }} }}</style>
</head>
<body class="doc-{id}">
<div class="langbar screen-only">{langbar}</div>
<section class="cover">
<div class="brand">{logo}<div><b>PS5 Theme Studio</b><small>{by} \u00b7 {based}</small></div></div>
<h1>{title}</h1>
<p class="sub">{sub}</p>
<div class="pills">{pills}</div>
{hero}
<div class="foot"><span>{repo_short}</span><span>{based}</span></div>
</section>
{toc}
<main>
{body}
</main>
<section class="colophon">{colophon}</section>
</body>
</html>
""".format(lang=lang, title=html.escape(d["title"]), version=version, sub=html.escape(d["sub"], quote=True), css=css,
           footer=footer.replace('"', "'"), id=doc["id"], langbar=langbar, logo=logo_svg(), by=f["by"], based=f["based"],
           pills="".join(pills), hero=hero, repo_short=REPO_URL.replace("https://", ""), toc=toc_html(toc, doc["id"], lang),
           body=body, colophon=colophon)


def index_html(meta, version, date, pdf=True):
    rows = []
    for lang in meta["languages"]:
        f = FRAME[lang]
        items = []
        for doc in meta["docs"]:
            name = NAME % (version, doc[lang]["file"])
            links = '<a href="%s.html">%s</a>' % (name, f["html"])
            if pdf:
                links += ' \u00b7 <a href="%s.pdf">%s</a>' % (name, f["pdf"])
            items.append("<li><b>%s</b><br><span>%s</span><br>%s</li>" % (html.escape(doc[lang]["title"]),
                                                                       html.escape(doc[lang]["sub"]), links))
        rows.append('<section lang="%s"><h2>%s <small>%s</small></h2><ul>%s</ul></section>'
                    % (lang, f["native"], f["index"], "".join(items)))
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PS5 Theme Studio {v} \u2013 Guides</title>
<style>body{{font:15px/1.5 "Segoe UI",system-ui,sans-serif;margin:0;background:#0d1226;color:#e8ebff}}
main{{max-width:880px;margin:0 auto;padding:40px 24px}}h1{{font-size:28px;margin:12px 0 4px}}p{{color:#aab2e0}}
.cols{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:24px;margin-top:24px}}section{{background:#151b3a;border:1px solid #273061;border-radius:14px;padding:18px 22px}}
h2{{margin:0 0 10px;font-size:18px}}h2 small{{color:#aab2e0;font-weight:400;font-size:14px;margin-left:6px}}ul{{list-style:none;padding:0;margin:0}}li{{margin:0 0 14px}}li span{{color:#aab2e0;font-size:13px}}
a{{color:#9fb0ff}}svg{{width:56px;height:56px}}</style></head>
<body><main>{logo}<h1>PS5 Theme Studio {v}</h1><p>{date} \u00b7 {langs}</p>
<div class="cols">{rows}</div></main></body></html>
""".format(v=version, logo=logo_svg(), date=date.isoformat(), rows="".join(rows),
           langs=" \u00b7 ".join(FRAME[x]["native"] for x in meta["languages"]))


def check(meta=None, marks=None, every_language=True):
    """The problems of the sources (empty when all is well). every_language: the guides must also cover every
    language the Studio offers (off for a quick look at one guide with --only)."""
    problems = []
    try:
        meta = meta or load_meta()
    except (Problem, ValueError, OSError) as e:
        return [str(e)]
    marks = load_marks() if marks is None else marks
    langs = meta.get("languages", [])
    if every_language:
        try:
            studio = app_languages()
        except Problem as e:
            problems.append(str(e))
            studio = []
        for lang in studio:
            if lang not in langs:
                problems.append("the Studio speaks %r, the guides do not: translate docs/manual/en into docs/manual/%s, "
                                "add it to manual.json and build_docs.FRAME, take its screenshots" % (lang, lang))
    for lang in langs:
        try:
            fmt_date(datetime.date(2000, 1, 1), lang)
        except KeyError:
            problems.append("%s: no month names for the date (MONTHS in tools/build_docs.py)" % lang)
    for doc in meta.get("docs", []):
        structure = {}
        for lang in langs:
            if lang not in doc or lang not in FRAME:
                problems.append("%s: no %s entry in manual.json or no frame texts" % (doc.get("id"), lang))
                continue
            path = os.path.join(DOCS, lang, doc["id"] + ".html")
            if not os.path.isfile(path):
                problems.append("missing %s" % shown(path))
                continue
            text = read(path)
            for key in re.findall(r"\{\{(\w+)\}\}", text):
                if key not in PLACEHOLDERS:
                    problems.append("%s/%s: unknown placeholder {{%s}}" % (lang, doc["id"], key))
            for m in FIGURE.finditer(text):
                shot, attrs = m.group(2), dict(ATTR.findall(m.group(3)))
                if not os.path.isfile(os.path.join(IMG, lang, shot + ".webp")):
                    problems.append("%s/%s: missing screenshot img/%s/%s.webp" % (lang, doc["id"], lang, shot))
                info = marks.get(lang, {}).get(shot) or {}
                for mid, _pos in mark_list(attrs.get("marks", "")):
                    if mid not in info.get("marks", {}):
                        problems.append("%s/%s: screenshot %s has no mark %r" % (lang, doc["id"], shot, mid))
            if text.count("<figure") != len(FIGURE.findall(text)) + text.count('<figure class="plain'):
                problems.append("%s/%s: a <figure> the build does not understand" % (lang, doc["id"]))
            for tag in ("section", "div", "figure", "ol", "ul", "table", "p"):
                opened = len(re.findall(r"<%s[\s>]" % tag, text))
                closed = text.count("</%s>" % tag)
                if opened != closed:
                    problems.append("%s/%s: <%s> opened %d times, closed %d times" % (lang, doc["id"], tag, opened, closed))
            if re.search(r"192\.168\.1\.\d+", text):
                problems.append("%s/%s: a real address; use {{ip}}" % (lang, doc["id"]))
            structure[lang] = (text.count("<h2"), text.count("<h3"), len(FIGURE.findall(text)), text.count('class="qa"'))
        if len(set(structure.values())) > 1:
            problems.append("%s: the languages differ in structure (h2, h3, figures, questions): %s" % (doc.get("id"), structure))
        if doc.get("hero"):
            for lang in langs:
                if not os.path.isfile(os.path.join(IMG, lang, doc["hero"] + ".webp")):
                    problems.append("%s: missing cover picture img/%s/%s.webp" % (doc.get("id"), lang, doc["hero"]))
    return problems


def find_browser(given=None):
    for path in ([given] if given else []) + [os.environ.get("PS5TS_BROWSER")] + BROWSERS:
        if path and os.path.isfile(path):
            return path
    for name in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chrome"):
        path = shutil.which(name)
        if path:
            return path
    return None


LAYOUT_PAGE = r"""<!DOCTYPE html><meta charset="utf-8"><title>layout</title><script>
(async () => {
  const jobs = await (await fetch('/jobs')).json(), out = [];
  const name = e => e.tagName.toLowerCase() + (e.className && e.className.baseVal === undefined ? '.' + String(e.className).trim().replace(/\s+/g, '.') : '');
  const text = e => (e.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 40);
  for (const j of jobs) {
    const f = document.createElement('iframe');
    f.style.cssText = 'border:0;width:' + j.width + ';height:1200px';
    f.src = j.url;
    document.body.append(f);
    await new Promise(r => { f.onload = r; });
    const d = f.contentDocument, w = f.contentWindow, seen = new Set();
    await d.fonts.ready;
    const say = (what, e) => { const k = what + ' ' + name(e); if (!seen.has(k)) { seen.add(k); out.push(j.name + ' (' + j.mode + '): ' + what + ': <' + name(e) + '> ' + text(e)); } };
    if (d.documentElement.scrollWidth > w.innerWidth + 1) say('the page is wider than the window by ' + (d.documentElement.scrollWidth - w.innerWidth) + ' px', d.body);
    for (const e of d.body.querySelectorAll('*')) {
      if (e.closest('svg') && e.tagName.toLowerCase() !== 'svg') continue;
      const r = e.getBoundingClientRect(), s = w.getComputedStyle(e);
      if (!r.width || !r.height || s.visibility === 'hidden') continue;
      /* cut off by what it is in */
      for (let p = e.parentElement; p && p !== d.body; p = p.parentElement) {
        if (w.getComputedStyle(p).overflowX === 'visible') continue;
        const q = p.getBoundingClientRect();
        if (r.right > q.right + 1.5 || r.left < q.left - 1.5 || r.bottom > q.bottom + 1.5 || r.top < q.top - 1.5) say('cut off by <' + name(p) + '>', e);
        break;
      }
      /* in the page margin: the text blocks keep their padding free on both sides */
      const b = e.parentElement.closest('main, .toc, .colophon');
      if (b) {
        const q = b.getBoundingClientRect(), c = w.getComputedStyle(b);
        if (r.right > q.right - parseFloat(c.paddingRight) + 1.5) say('reaches ' + Math.round(r.right - q.right + parseFloat(c.paddingRight)) + ' px into the right margin', e);
        if (r.left < q.left + parseFloat(c.paddingLeft) - 1.5) say('reaches ' + Math.round(q.left + parseFloat(c.paddingLeft) - r.left) + ' px into the left margin', e);
      }
      if (s.display !== 'inline' && e.clientWidth && e.scrollWidth > e.clientWidth + 1.5) say('too narrow for what is in it by ' + (e.scrollWidth - e.clientWidth) + ' px', e);
    }
    f.remove();
  }
  await fetch('/result', {method: 'POST', body: JSON.stringify(out)});
})().catch(e => fetch('/result', {method: 'POST', body: JSON.stringify(['the measuring failed: ' + e])}));
</script><body></body>"""


def layout_problems(browser, pages, profile, seconds=150):
    """What does not fit in the guides: [(name, html text)] is laid out by the browser as it is printed (A4) and
    in a window, a tablet's and a phone's width; returns a text for everything cut off, in the page margins or
    wider than its box. The browser reads the pages from a server on this PC only and sends the result back."""
    docs, jobs, got, done = {}, [], [], threading.Event()
    for i, (name, text) in enumerate(pages):
        docs["/print/%d" % i] = text.replace("@media print", "@media all").replace("@media screen", "@media not all")
        docs["/screen/%d" % i] = text
        jobs.append({"name": name, "mode": "PDF", "width": "210mm", "url": "/print/%d" % i})
        for mode, width in (("window", "1280px"), ("tablet", "800px"), ("phone", "390px")):
            jobs.append({"name": name, "mode": mode, "width": width, "url": "/screen/%d" % i})

    class Handler(http.server.BaseHTTPRequestHandler):
        def answer(self, kind, body):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.answer("text/html; charset=utf-8", LAYOUT_PAGE.encode("utf-8"))
            elif self.path == "/jobs":
                self.answer("application/json", json.dumps(jobs).encode("utf-8"))
            elif self.path in docs:
                self.answer("text/html; charset=utf-8", docs[self.path].encode("utf-8"))
            else:
                self.send_error(404)

        def do_POST(self):
            got.extend(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.answer("text/plain", b"ok")
            done.set()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    proc = None
    try:
        # a debugging port keeps the headless browser open until it is ended here (it closes at once without a task)
        proc = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                                 "--disable-extensions", "--user-data-dir=" + profile, "--remote-debugging-port=0",
                                 "--window-size=1400,1300", "http://127.0.0.1:%d/" % server.server_address[1]],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not done.wait(seconds):
            raise Problem("the browser did not measure the guides within %d seconds" % seconds)
    finally:
        server.shutdown()
        server.server_close()
        if proc:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
    return got


def print_pdf(browser, html_path, pdf_path, profile):
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
    cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
           "--user-data-dir=" + profile, "--no-pdf-header-footer", "--generate-pdf-document-outline",
           "--run-all-compositor-stages-before-draw", "--virtual-time-budget=10000",
           "--print-to-pdf=" + pdf_path, pathlib.Path(html_path).resolve().as_uri()]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    # Edge 159 and later: msedge.exe hands over to the browser and returns at once, the PDF comes
    # later. Wait until the browser is gone (its lockfile in the profile) and the PDF has stopped growing.
    lock, end, last = os.path.join(profile, "lockfile"), time.time() + 180, -1
    while time.time() < end:
        size = os.path.getsize(pdf_path) if os.path.isfile(pdf_path) else -1
        if size >= 10000 and size == last and not os.path.exists(lock):
            break
        last = size
        time.sleep(0.5)
    if not os.path.isfile(pdf_path) or os.path.getsize(pdf_path) < 10000:
        raise Problem("the browser made no PDF of %s (%s): %s" % (os.path.basename(html_path), r.returncode,
                                                                  r.stderr.decode("utf-8", "replace")[-400:]))
    with open(pdf_path, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise Problem("%s is not a PDF" % pdf_path)


def pdf_details(pdf_path, title, lang):
    """Title, author and language in the PDF (with pypdf, when it is installed); returns the page count or None."""
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        print("WARNING: pypdf is missing (python -m pip install pypdf): %s stays without title, author and language, "
              "and its pages are not counted" % os.path.basename(pdf_path), file=sys.stderr)
        return None
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # the browser's PDFs make it warn about their trailer
    reader = PdfReader(pdf_path)
    writer = PdfWriter(clone_from=reader)
    writer.add_metadata({"/Title": title, "/Author": "strongt1me", "/Subject": "PS5 Theme Studio",
                         "/Creator": "PS5 Theme Studio, tools/build_docs.py"})
    try:
        from pypdf.generic import NameObject, TextStringObject
        writer._root_object[NameObject("/Lang")] = TextStringObject(lang)
    except Exception:  # an older pypdf: the language stays unset
        pass
    buf = io.BytesIO()
    writer.write(buf)
    with open(pdf_path, "wb") as f:
        f.write(buf.getvalue())
    return len(reader.pages)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="only check the sources")
    ap.add_argument("--draft", action="store_true", help="build although the guides were not reviewed for VERSION")
    ap.add_argument("--no-pdf", action="store_true", help="HTML only")
    ap.add_argument("--browser", help="path of msedge.exe or chrome.exe")
    ap.add_argument("--out", help="output folder (default release/docs/<VERSION>)")
    ap.add_argument("--only", metavar="DOC[:LANG]",
                    help="a quick look at one guide while writing it: quickstart, manual or faq, optionally :LANG "
                         "(no index, no ZIP)")
    args = ap.parse_args(argv)
    version = rel.VERSION
    try:
        meta = load_meta()
    except (Problem, ValueError, OSError) as e:
        print("ERROR: %s" % e)
        return 1
    if args.only:
        doc_id, _, lang = args.only.partition(":")
        meta["docs"] = [d for d in meta["docs"] if d["id"] == doc_id]
        meta["languages"] = [lang] if lang else meta["languages"]
        if not meta["docs"] or not set(meta["languages"]) <= set(FRAME):
            print("ERROR: --only takes quickstart, manual or faq, optionally with :%s" % " or :".join(sorted(FRAME)))
            return 1
    problems = check(meta, every_language=not args.only)
    if problems:
        for p in problems:
            print("ERROR: " + p)
        return 1
    if args.check:
        print("ok: the guides are complete in %s (reviewed for %s)" % (", ".join(meta["languages"]), meta["reviewed_for"]))
        return 0
    draft = meta["reviewed_for"] != version
    if draft and not args.draft:
        print("ERROR: the guides were last reviewed for %s, this is %s. Read them against CHANGELOG.md, change what "
              "changed, then set \"reviewed_for\": \"%s\" in docs/manual/manual.json (or use --draft for a look)."
              % (meta["reviewed_for"], version, version))
        return 1
    browser = None if args.no_pdf else find_browser(args.browser)
    if not args.no_pdf and not browser:
        print("ERROR: Microsoft Edge or Chrome not found: pass --browser <path> (or --no-pdf)")
        return 1
    out = args.out or os.path.join(OUT_BASE, version)
    os.makedirs(out, exist_ok=True)
    date = release_date(version)
    marks = load_marks()
    made, built = [], []
    profile = tempfile.mkdtemp(prefix="ps5ts-docs-browser-")
    try:
        for doc in meta["docs"]:
            for lang in meta["languages"]:
                name = NAME % (version, doc[lang]["file"])
                html_path = os.path.join(out, name + ".html")
                with open(html_path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(build_html(doc, lang, meta, marks, version, date, draft))
                made.append(html_path)
                built.append((doc, lang, name, html_path))
        if browser:
            pages = [("%s/%s" % (lang, doc["id"]), read(html_path)) for doc, lang, name, html_path in built]
            if not args.only:
                pages.append(("index", index_html(meta, version, date)))
            cut = layout_problems(browser, pages, profile)
            if cut:
                raise Problem("something is cut off or runs out of the page (docs/manual/style.css):\n  " + "\n  ".join(cut[:40]))
            print("  layout: nothing is cut off in %d pages (PDF, window, tablet and phone)" % len(pages))

        def pdf(i):  # each with a browser profile of its own: they print side by side
            print_pdf(browser, built[i][3], os.path.join(out, built[i][2] + ".pdf"), os.path.join(profile, "pdf%d" % i))

        if browser:
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                list(pool.map(pdf, range(len(built))))
        for doc, lang, name, html_path in built:
            line = "  %s.html (%d KB)" % (name, os.path.getsize(html_path) // 1024)
            if browser:
                pdf_path = os.path.join(out, name + ".pdf")
                pages = pdf_details(pdf_path, "%s \u2013 PS5 Theme Studio %s" % (doc[lang]["title"], version), lang)
                made.append(pdf_path)
                line += ", .pdf (%d KB%s)" % (os.path.getsize(pdf_path) // 1024, ", %d pages" % pages if pages else "")
            print(line)
    except Problem as e:
        print("ERROR: %s" % e)
        return 1
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if args.only:
        return 0
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(index_html(meta, version, date, pdf=bool(browser)))
    zip_path = os.path.join(out, NAME % (version, "Docs-HTML") + ".zip")
    folder = NAME % (version, "Docs")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        info = zipfile.ZipInfo(folder + "/index.html", date_time=date.timetuple()[:6])
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, index_html(meta, version, date, pdf=False))
        for path in sorted(p for p in made if p.endswith(".html")):
            info = zipfile.ZipInfo(folder + "/" + os.path.basename(path), date_time=date.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(path, "rb") as f:
                z.writestr(info, f.read())
    # what these files were built from: tools/make_release_zip.py ships them only when they match the tag
    stamp_path = os.path.join(out, STAMP)
    if browser:
        files = [p for p in made if p.endswith(".pdf")] + [zip_path]
        stamp = {"version": version, "reviewed_for": meta["reviewed_for"], "draft": draft,
                 "sources": source_ids(), "uncommitted": sources_changed(),
                 "files": {os.path.basename(p): file_sha256(p) for p in files}}
        with open(stamp_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(stamp, f, indent=1)
            f.write("\n")
    elif os.path.exists(stamp_path):
        os.remove(stamp_path)  # the PDFs there were not rebuilt now
    print("written: %s (%s)%s" % (shown(out), os.path.basename(zip_path), "  [DRAFT]" if draft else ""))
    if browser and stamp["uncommitted"]:
        print("note: docs/manual or this tool has uncommitted changes: commit them and build again before a release")
    return 0


if __name__ == "__main__":
    sys.exit(main())
