#!/usr/bin/env python3
"""Static dev server for the preview harness: serves studio/ on 127.0.0.1 with Cache-Control: no-store.

  python -I studio/dev/serve.py [port]      (default 4471), then open http://127.0.0.1:4471/dev/preview.html
"""
import functools
import http.server
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map, **{
        '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.otf': 'font/otf', '.ttf': 'font/ttf',
        '.svg': 'image/svg+xml', '.mp4': 'video/mp4', '.webp': 'image/webp'})

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4471
    http.server.ThreadingHTTPServer(('127.0.0.1', port), functools.partial(Handler, directory=ROOT)).serve_forever()
