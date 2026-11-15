"""Canonical bounded action bindings; tokens authenticate intent, never grant roles."""
import base64
import hashlib
import hmac
import json
from app.api.problems import Problem


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def sign(binding, secret):
    wire=canonical(binding)
    return base64.urlsafe_b64encode(wire).decode().rstrip('=')+'.'+hmac.new(secret.encode(),wire,hashlib.sha256).hexdigest()


def verify(token,binding,secret):
    if not hmac.compare_digest(token.encode(),sign(binding,secret).encode()):
        raise Problem(409,'replay_preview_invalid','Preview does not match this action, principal, query or selection')
