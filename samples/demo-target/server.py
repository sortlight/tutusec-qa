"""Practice target for dynamic testing. Deliberately flawed, holds no real data, standard library only."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

PRODUCTS = [{"id": 1, "name": "House blend", "price": 9500}, {"id": 2, "name": "Dark roast", "price": 11000}]
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Demo target</title>
<meta name="viewport" content="width=device-width,initial-scale=1"></head><body><main><h1>Demo target</h1>
<form action="/search"><label>Search <input name="q" required></label><button>Search</button></form>
<h2>Sign in</h2><form action="/login" method="post"><label>Email <input id="email" name="email"></label>
<label>Password <input id="password" name="password" type="password"></label><button id="signin">Sign in</button></form>
<a href="/missing-page">Returns policy</a></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "DemoTarget/1.0"

    def reply(self, status, body, ctype="application/json", headers=()):
        data = (json.dumps(body) if ctype == "application/json" else body).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def body(self):
        return self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 100_000))

    def do_GET(self):
        url = urlsplit(self.path)
        q = parse_qs(url.query)
        if url.path == "/":
            return self.reply(200, PAGE, "text/html; charset=utf-8", [("Set-Cookie", "sid=demo")])
        if url.path == "/search":
            # Flaw: the search term is written into the page without escaping
            return self.reply(200, f"<!doctype html><html lang='en'><title>Search</title><main><h1>Results for {q.get('q', [''])[0]}</h1></main></html>", "text/html; charset=utf-8")
        if url.path == "/api/products":
            if "limit" in q:
                limit = int(q["limit"][0])  # Flaw: text such as "abc" causes a server error
                return self.reply(200, PRODUCTS[:limit])
            return self.reply(200, PRODUCTS)
        if url.path == "/api/account":
            return self.reply(200, {"email": "demo@example.invalid"})  # Flaw: no sign-in check
        self.reply(404, {"error": "Not found"})

    do_HEAD = do_GET

    def do_POST(self):
        raw = self.body()
        if self.path == "/login":
            ok = parse_qs(raw.decode("utf-8", "replace")).get("password") == ["demo-pass"]
            return self.reply(200 if ok else 401, f"<!doctype html><html lang='en'><title>Account</title><main><h1>{'Welcome back' if ok else 'Wrong password'}</h1></main></html>", "text/html; charset=utf-8")
        if self.path == "/api/orders":
            try:
                data = json.loads(raw)
                if not isinstance(data.get("product_id"), int) or not isinstance(data.get("quantity"), int) or data["quantity"] < 1:
                    raise ValueError
            except (ValueError, AttributeError):
                return self.reply(400, {"error": "Invalid order"})
            return self.reply(201, {"ok": True})
        self.reply(404, {"error": "Not found"})

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (ValueError, IndexError):
            try:
                self.reply(500, {"error": "Internal error"})
            except OSError:
                pass
        except OSError:
            self.close_connection = True

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
