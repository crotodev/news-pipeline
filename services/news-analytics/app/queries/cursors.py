"""Versioned HMAC tokens bind continuations to filters, order and live watermark."""

import base64
import hashlib
import hmac
import json
import time


class InvalidCursor(ValueError):
    pass


class CursorCodec:
    def __init__(self, secret: str, ttl_seconds: int = 900):
        self.key = hmac.digest(secret.encode(), b"article-cursor-v1", "sha256")
        self.ttl = ttl_seconds

    def encode(self, *, filter_hash, sort, last, watermark, window, now=None):
        now = int(time.time() if now is None else now)
        body = json.dumps(
            dict(
                v=1,
                filter_hash=filter_hash,
                sort=sort,
                last=last,
                watermark=watermark,
                window=window,
                exp=now + self.ttl,
            ),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
        data = base64.urlsafe_b64encode(body).rstrip(b"=")
        signature = base64.urlsafe_b64encode(hmac.digest(self.key, data, "sha256")).rstrip(b"=")
        return (data + b"." + signature).decode()

    def decode(self, token, *, filter_hash, sort, now=None):
        try:
            if not isinstance(token, str) or len(token) > 8192:
                raise ValueError
            data, signature = token.encode("ascii").split(b".")
            expected = base64.urlsafe_b64encode(hmac.digest(self.key, data, "sha256")).rstrip(b"=")
            if not hmac.compare_digest(expected, signature):
                raise ValueError
            body = json.loads(base64.b64decode(data + b"=" * (-len(data) % 4), altchars=b"-_", validate=True))
            if (
                body["v"] != 1
                or body["exp"] <= int(time.time() if now is None else now)
                or body["filter_hash"] != filter_hash
                or body["sort"] != sort
                or not isinstance(body["last"], list)
                or len(body["last"]) != 2
                or not isinstance(body["last"][1], str)
                or len(body["window"]) != 2
            ):
                raise ValueError
            return body
        except (ValueError, KeyError, TypeError, UnicodeError, OverflowError):
            raise InvalidCursor("Invalid, expired or mismatched cursor") from None
