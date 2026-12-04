"""Receiver for the i18n harvest (tools/harvest_crawl.js): the editor page POSTs its collected texts here, 127.0.0.1 only.

  python -I tools/harvest_collector.py lang/_harvest_raw.json [port]
"""
import http.server
import sys

OUT = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 4455


ALLOWED = ('http://127.0.0.1:4444', 'http://localhost:4444')   # the editor page; no other site may write


class H(http.server.BaseHTTPRequestHandler):
    def _cors(self):
        origin = self.headers.get('Origin', '')
        if origin in ALLOWED:
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        if self.headers.get('Origin', '') not in ALLOWED:
            self.send_response(403)
            self.end_headers()
            return
        n = int(self.headers.get('Content-Length') or 0)
        data = self.rfile.read(n)
        with open(OUT, 'wb') as f:
            f.write(data)
        self.send_response(200)
        self._cors()
        self.end_headers()
        self.wfile.write(b'ok')
        print('received', len(data), 'bytes', flush=True)

    def log_message(self, *a):
        pass


http.server.HTTPServer(('127.0.0.1', PORT), H).serve_forever()
