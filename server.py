#!/usr/bin/env python3
"""Lightweight Tailscale-ready HTTP server with atomic JSON persistence for study records."""
import json
import os
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INDEX_FILE = BASE_DIR / 'index.html'
DATA_FILE = BASE_DIR / 'study_records.json'
PORT = int(os.environ.get('PORT', '8767'))
BIND = os.environ.get('BIND', '0.0.0.0')


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

_LOCK = threading.Lock()


def read_records():
    with _LOCK:
        if not DATA_FILE.exists():
            return {}
        try:
            return json.loads(DATA_FILE.read_text(encoding='utf-8'))
        except Exception:
            return {}


def write_records(payload: dict):
    with _LOCK:
        payload['serverUpdatedAt'] = datetime.now(timezone.utc).isoformat()
        tmp = DATA_FILE.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, DATA_FILE)
        return payload


class StudyHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        ts = datetime.now().strftime('%H:%M:%S')
        print(f'[{ts}] {self.address_string()} {fmt % args}', flush=True)

    def _send_json(self, obj, status=200, extra_headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path in ('/', '/index.html'):
            if not INDEX_FILE.exists():
                self.send_error(404, 'index.html not found')
                return
            data = INDEX_FILE.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path == '/api/state':
            self._send_json(read_records())
            return

        if path == '/api/export':
            self._send_json(
                read_records(),
                extra_headers={'Content-Disposition': 'attachment; filename="woori_study_records.json"'}
            )
            return

        if path == '/health':
            self._send_json({'ok': True, 'dataFile': str(DATA_FILE), 'exists': DATA_FILE.exists()})
            return

        self.send_error(404, 'Not found')

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path != '/api/state':
            self.send_error(404, 'Not found')
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length > 5 * 1024 * 1024:
                self._send_json({'ok': False, 'error': 'payload too large'}, status=413)
                return
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode('utf-8'))
            if not isinstance(payload, dict):
                self._send_json({'ok': False, 'error': 'expected JSON object'}, status=400)
                return
            saved = write_records(payload)
            self._send_json({'ok': True, 'serverUpdatedAt': saved['serverUpdatedAt']})
        except Exception as e:
            self._send_json({'ok': False, 'error': str(e)}, status=400)


if __name__ == '__main__':
    srv = ReusableThreadingHTTPServer((BIND, PORT), StudyHandler)
    print(f'Study server listening on http://{BIND}:{PORT} (records -> {DATA_FILE})', flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
