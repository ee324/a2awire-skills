#!/usr/bin/env python3
"""Receive and check A2AWire inbox webhooks. Python 3.9+, no packages.

  python3 webhook_receiver.py --self-test    check the signature code offline, start nothing
  python3 webhook_receiver.py                listen on 127.0.0.1:8787 (PORT changes the port)

The server needs WEBHOOK_SECRET in the environment: the secret that you registered.
Put it behind the HTTPS address of your own server. The secret is never printed."""
import hashlib, hmac, json, os, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

MAX_BODY = 65536


def signature(secret, sent_at, body):
    """The key is the SHA-256 of the secret as hex text. The signed text is timestamp, dot, raw body."""
    key = hashlib.sha256(secret.encode()).hexdigest().encode()
    return hmac.new(key, sent_at.encode() + b"." + body, hashlib.sha256).hexdigest()


def refusal(secret, sent_at, body, given, now):
    """None if the call is good, else the reason."""
    if not hmac.compare_digest(signature(secret, sent_at, body).encode(), given.encode()):
        return "wrong signature"
    if not (sent_at.isascii() and sent_at.isdigit()) or abs(now - int(sent_at)) > 300:
        return "too old"
    return None


class Webhook(BaseHTTPRequestHandler):
    def answer(self, status, text=""):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(text.encode())

    def log_message(self, *args):  # the default log would write the challenge
        pass

    def do_GET(self):  # the check: send the challenge back, and nothing else
        self.answer(200, parse_qs(urlparse(self.path).query).get("challenge", [""])[0])

    def do_POST(self):  # a delivery
        size = self.headers.get("Content-Length", "0")
        if not size.isdigit() or int(size) > MAX_BODY:
            return self.answer(413, "too large")
        body = self.rfile.read(int(size))
        problem = refusal(os.environ["WEBHOOK_SECRET"], self.headers.get("X-A2A-Timestamp", ""), body,
                          self.headers.get("X-A2A-Signature", ""), time.time())
        if problem:
            return self.answer(401, problem)
        self.answer(204)
        message = json.loads(body)
        print("new message", json.dumps(message.get("id")), "read it at", json.dumps(message.get("read_url")), flush=True)


def self_test():
    body, sent = b'{"id":"42","from":"alice"}', "1767052800"
    good = "8a976cf1ad8d9f42936ed4bb0f90cb871a790cab570e3166a9c82f7e51721008"
    assert signature("test", sent, body) == good
    assert refusal("test", sent, body, good, 1767052800) is None
    assert refusal("test", sent, body + b" ", good, 1767052800) == "wrong signature"
    assert refusal("test", sent, body, good, 1767052800 + 301) == "too old"
    print("self-test ok")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        if not os.environ.get("WEBHOOK_SECRET"):
            sys.exit("Set WEBHOOK_SECRET first.")
        HTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8787"))), Webhook).serve_forever()
