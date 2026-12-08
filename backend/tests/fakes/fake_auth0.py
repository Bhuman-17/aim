"""
fake_auth0.py — A stand-in for Auth0 in tests: an RSA key, its JWKS served over local HTTP, and tokens
signed with it. No Auth0 account and no network beyond 127.0.0.1.

Called by: tests/unit/core/test_security.py, tests/integration/test_auth0_path.py
Calls:     cryptography (RSA key), PyJWT (signing, PyJWKClient), http.server (the JWKS endpoint)
Tested in: (a fake; the tests above use it)
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

DOMAIN = "aim-test.eu.auth0.com"
AUDIENCE = "https://api.aim.test"
NAMESPACE = "https://aim.test"
KID = "test-key-1"


def new_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeAuth0:
    def __init__(self) -> None:
        self.key = new_key()
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        self.jwks = {"keys": [{**public, "kid": KID, "use": "sig", "alg": "RS256"}]}
        self.url = ""

    def token(self, key: rsa.RSAPrivateKey | None = None, kid: str = KID, **claims: Any) -> str:
        """A signed access token; any claim can be overridden, or dropped by passing None."""
        now = int(time.time())
        body: dict[str, Any] = {
            "iss": f"https://{DOMAIN}/",
            "aud": AUDIENCE,
            "sub": "auth0|test-user",
            "iat": now,
            "exp": now + 600,
            f"{NAMESPACE}/email": "Asha@Example.com",
            f"{NAMESPACE}/email_verified": True,
            f"{NAMESPACE}/name": "Asha",
        }
        body.update(claims)
        body = {k: v for k, v in body.items() if v is not None}
        return jwt.encode(body, key or self.key, algorithm="RS256", headers={"kid": kid})

    @contextmanager
    def serving(self) -> Iterator[str]:
        """Serve the JWKS on http://127.0.0.1:<free port>/.well-known/jwks.json while inside."""
        jwks = json.dumps(self.jwks).encode()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - the http.server API
                if self.path != "/.well-known/jwks.json":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(jwks)

            def log_message(self, *args: Any) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.url = f"http://127.0.0.1:{server.server_address[1]}/.well-known/jwks.json"
        try:
            yield self.url
        finally:
            server.shutdown()
            server.server_close()
