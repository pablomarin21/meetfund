"""docs/ on http://127.0.0.1:8772/ for the checks, served the way GitHub Pages serves it: text compressed with gzip, and a
connection queue long enough for a page that asks for 36 logos at once (Python's default of 5 drops some, and the page then
shows initials where the logos go).

  python3 scripts/serve.py [port] [folder]      # defaults: 8772 and docs/"""
import functools, gzip, http.server, io, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT = ('.html', '.js', '.json', '.css', '.svg', '.xml', '.txt', '.webmanifest')


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path) and self.path.split('?')[0].endswith('/'):
            path = os.path.join(path, 'index.html')
        if path.endswith(TEXT) and os.path.isfile(path) and 'gzip' in (self.headers.get('Accept-Encoding') or ''):
            with open(path, 'rb') as f:
                body = gzip.compress(f.read(), 6)
            self.send_response(200)
            self.send_header('Content-Type', self.guess_type(path))
            self.send_header('Content-Encoding', 'gzip')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            return io.BytesIO(body)
        return super().send_head()


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True

    def handle_error(self, request, client_address):  # a browser that closes with files still on their way is no error
        pass


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8772
    folder = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'docs')
    print(f'serving {folder} on http://127.0.0.1:{port}/', flush=True)
    Server(('127.0.0.1', port), functools.partial(Handler, directory=folder)).serve_forever()
