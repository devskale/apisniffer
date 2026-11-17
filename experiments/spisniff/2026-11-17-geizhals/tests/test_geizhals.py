"""Tests für das geizhals-Modul: JWT-Bau als reine Funktion, Live-Smoke separat.

Kein Netz in den Unit-Tests — die Naht ist build_token/request_fingerprint.
Live-Checks (search/product) laufen als opt-in: python3 tests/test_live.py
"""
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geizhals import (Geizhals, GeizhalsError, GH_HMAC_SECRET, GH_TOKEN_ID,
                      build_token, request_fingerprint)


class TestFingerprint(unittest.TestCase):
    def test_post_fingerprint_format(self):
        body = '{"query":"ps5"}'
        fp = request_fingerprint("POST", body)
        # sha256 hex digest
        self.assertRegex(fp, r"^[0-9a-f]{64}$")

    def test_get_fingerprint_format(self):
        fp = request_fingerprint("GET", query="device_id=42")
        self.assertRegex(fp, r"^[0-9a-f]{64}$")

    def test_fingerprint_deterministic(self):
        self.assertEqual(request_fingerprint("POST", '{"a":1}'),
                         request_fingerprint("POST", '{"a":1}'))

    def test_fingerprint_differs_per_body(self):
        self.assertNotEqual(request_fingerprint("POST", '{"a":1}'),
                            request_fingerprint("POST", '{"a":2}'))


class TestToken(unittest.TestCase):
    def test_token_structure(self):
        token = build_token("POST", '{"query":"ps5"}')
        self.assertTrue(token.startswith("Bearer "))
        parts = token[7:].split(".")
        self.assertEqual(len(parts), 3, "JWT braucht 3 Teile")

        header = json.loads(__import__("base64").urlsafe_b64decode(parts[0] + "=="))
        self.assertEqual(header["alg"], "HS256")
        self.assertEqual(header["typ"], "JWT")

        payload = json.loads(__import__("base64").urlsafe_b64decode(parts[1] + "=="))
        self.assertEqual(payload["token_id"], GH_TOKEN_ID)
        self.assertLessEqual(payload["iat"], int(time.time()) + 1)
        self.assertRegex(payload["request_fingerprint"], r"^[0-9a-f]{64}$")

    def test_signature_verifies(self):
        import base64
        import hashlib
        import hmac as hmac_mod
        token = build_token("POST", '{"query":"ps5"}')
        signing_input = token[7:].rsplit(".", 1)[0]
        sig = token[7:].rsplit(".", 1)[1]
        expected = base64.urlsafe_b64encode(
            hmac_mod.new(GH_HMAC_SECRET.encode(), signing_input.encode(),
                         hashlib.sha256).digest()).rstrip(b"=").decode()
        self.assertEqual(sig, expected, "Signatur muss mit Secret verifizierbar sein")

    def test_token_bound_to_request(self):
        # Fingerprint im Payload muss zum Body passen → Token nicht übertragbar
        t1 = build_token("POST", '{"query":"a"}')
        t2 = build_token("POST", '{"query":"b"}')
        self.assertNotEqual(t1, t2)


class TestClient(unittest.TestCase):
    def test_loc_validation(self):
        with self.assertRaises(ValueError):
            Geizhals(loc="uk")

    def test_error_wrapped(self):
        gh = Geizhals()
        # urlopen wirft HTTPError 403 → GeizhalsError, kein Leak
        import urllib.error
        with patch("geizhals.urllib.request.urlopen",
                   side_effect=urllib.error.HTTPError(
                       "url", 403, "Forbidden", None, None)):
            with self.assertRaises(GeizhalsError) as ctx:
                gh.search("x")
            self.assertIn("403", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
