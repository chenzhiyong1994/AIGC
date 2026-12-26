"""Optional loopback-only renderer. Static editing and draft downloads work without this server."""
from __future__ import annotations

from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import secrets
import threading
import webbrowser

from .studio import page, publish


def create_server(folder, manifest, draft):
    model = manifest['model']
    html = page(model, draft, live=True).encode()
    prefix = '/' + secrets.token_hex(24) + '/'
    files = {}
    for name in [a['src'] for a in model['assets']] + [x['thumb'] for x in model['meta'].values()]:
        path = folder/'media'/name
        if (not re.fullmatch(r'[a-zA-Z0-9_-]+\.(mp4|jpg)', name)
                or not path.resolve().is_relative_to(folder.resolve()) or not path.is_file()):
            raise ValueError('预览素材无效，请重新生成')
        files['media/'+name] = path
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body):
            if isinstance(body, dict):
                mime = 'application/json'
                body = json.dumps(body, ensure_ascii=False).encode()
            else:
                mime = 'text/html; charset=utf-8'
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Frame-Options', 'DENY')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get('Host') != host or not self.path.startswith(prefix):
                return self.send_error(404)
            resource = self.path[len(prefix):]
            if resource == '':
                return self.reply(200, html)
            if resource not in files:
                return self.send_error(404)
            path = files[resource]
            try:
                if not path.resolve().is_relative_to(folder.resolve()) or not path.is_file():
                    return self.send_error(404)
                length = path.stat().st_size
            except OSError:
                return self.send_error(404)
            requested = self.headers.get('Range')
            lo, hi = 0, length-1
            if requested:
                match = re.fullmatch(r'bytes=(\d{1,18})-(\d{0,18})', requested)
                if not match:
                    return self.send_error(416)
                lo, hi = int(match[1]), min(int(match[2] or hi), hi)
                if not 0 <= lo <= hi:
                    return self.send_error(416)
            self.send_response(206 if requested else 200)
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Type', 'video/mp4' if path.suffix == '.mp4' else 'image/jpeg')
            self.send_header('Cache-Control', 'no-store')
            if requested:
                self.send_header('Content-Range', f'bytes {lo}-{hi}/{length}')
            left = hi-lo+1
            self.send_header('Content-Length', str(left))
            self.end_headers()
            try:
                with path.open('rb') as f:
                    f.seek(lo)
                    while left:
                        block = f.read(min(256 * 1024, left))
                        if not block:
                            break
                        self.wfile.write(block)
                        left -= len(block)
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                pass

        def do_POST(self):
            if (self.path != prefix+'export' or self.headers.get('Host') != host
                    or self.headers.get('Origin') != 'http://'+host
                    or self.headers.get_content_type() != 'application/json'
                    or self.headers.get('X-Studio') != '1'):
                return self.send_error(403)
            size = self.headers.get('Content-Length','')
            if not re.fullmatch(r'[0-9]{1,7}', size) or not 0 < int(size) <= 1048576:
                return self.send_error(413)
            if not lock.acquire(blocking=False):
                return self.reply(409, {'error':'已有版本正在导出'})
            try:
                self.connection.settimeout(15)
                edit = json.loads(self.rfile.read(int(size)).decode('utf-8'))
                key = datetime.now().strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(3)
                out = folder/'exports'/key
                if not out.resolve().is_relative_to(folder.resolve()):
                    raise ValueError('请使用独立的本地导出目录')
                record = publish(folder, manifest, edit, out, True)
                resource = key+'.mp4'
                files[resource] = out/'video.mp4'
                self.reply(200, dict(url=resource, revision=key, frames=record['frames'],
                                     rendered=record['rendered'], reused=record['reused'],
                                     review=record['review'], overlaps=record['overlaps']))
            except (ValueError, KeyError, TypeError, OSError, OverflowError, RecursionError) as e:
                self.reply(400, {'error':str(e)[:500]})
            finally:
                lock.release()

    service = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    host = '127.0.0.1:'+str(service.server_port)
    return service, 'http://'+host+prefix


def serve(folder, manifest, draft, launch=False):
    server, url = create_server(folder, manifest, draft)
    with server:
        print(url, flush=True)
        print('仅限本机。导出期间请保持窗口打开，结束时按 Ctrl+C。', flush=True)
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return dict(stopped=True)
