"""A tiny stand-in for the Stripe API, used only by the end-to-end tests.

It accepts "create Checkout Session" calls, remembers the last one and answers with
a session whose payment page is served here too. The test then sends a signed
webhook to the API, like Stripe would after a payment.
"""

import itertools
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl

PUBLIC_URL = "http://localhost:12111"
counter = itertools.count(1)
last_session = {}


class Handler(BaseHTTPRequestHandler):
    def _json(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/v1/checkout/sessions":
            return self._json(404, {"error": {"message": f"not faked: {self.path}"}})
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        params = dict(parse_qsl(body))
        sid = f"cs_test_e2e_{next(counter)}"
        last_session.clear()
        last_session.update({"id": sid, "params": params})
        return self._json(
            200,
            {"id": sid, "object": "checkout.session", "url": f"{PUBLIC_URL}/pay/{sid}"},
        )

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            return self.end_headers()
        if self.path == "/_last":
            return self._json(200, last_session)
        if self.path.startswith("/pay/"):
            page = b"<!doctype html><title>Stripe (Test)</title><h1>Testzahlung</h1>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            return self.wfile.write(page)
        return self._json(404, {})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 12111), Handler).serve_forever()
