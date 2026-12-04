#!/usr/bin/env python3
"""Records a PS5's kernel log (klogsrv, TCP port 3232) into a file, with the PC's time on every line.

    python -I tools/klog_record.py <ps5-ip> [--port 3232] [--out klog.txt]

Read-only: it only connects and reads. When the connection drops (a kernel panic takes the console
down) it notes that and keeps trying to reconnect, so the file ends with the last lines before the
crash. Stop it with Ctrl+C.
"""
import argparse
import datetime
import socket
import sys
import time


def stamp():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('host')
    ap.add_argument('--port', type=int, default=3232)
    ap.add_argument('--out', default='klog.txt')
    a = ap.parse_args()
    with open(a.out, 'a', encoding='utf-8', errors='replace') as out:
        def note(text):
            out.write(f'{stamp()} ### {text}\n')
            out.flush()
            print(f'{stamp()} {text}', flush=True)

        note(f'recording {a.host}:{a.port} -> {a.out}')
        connected_once = False
        while True:
            try:
                with socket.create_connection((a.host, a.port), timeout=5) as s:
                    # the kernel log is chatty; 30 s of silence means the console is gone
                    # (a panic leaves the connection open without a close)
                    s.settimeout(30)
                    note('connected' if not connected_once else 'connected again')
                    connected_once = True
                    rest = b''
                    try:
                        while True:
                            data = s.recv(65536)
                            if not data:
                                note('connection closed by the PS5')
                                break
                            rest += data
                            *lines, rest = rest.split(b'\n')
                            for line in lines:
                                out.write(f'{stamp()} {line.decode("utf-8", "replace").rstrip()}\n')
                            out.flush()
                    finally:
                        # a line cut off by a crash is the most interesting one: keep it
                        if rest.strip():
                            out.write(f'{stamp()} {rest.decode("utf-8", "replace").rstrip()}  [cut off]\n')
                            out.flush()
            except KeyboardInterrupt:
                note('stopped')
                return 0
            except OSError as e:  # socket.timeout included
                note(f'no connection ({e.__class__.__name__}); retrying')
            try:
                time.sleep(2)
            except KeyboardInterrupt:
                note('stopped')
                return 0


if __name__ == '__main__':
    sys.exit(main())
