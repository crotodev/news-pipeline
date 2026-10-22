"""Argon2id password handling and bounded per-process login admission."""
from dataclasses import dataclass
from time import monotonic
from threading import Lock

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)
# Unknown users still pay the same verification cost.
_dummy_hash = _hasher.hash("unused-dummy-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(digest: str | None, password: str) -> bool:
    try:
        valid = _hasher.verify(digest or _dummy_hash, password)
        return bool(digest) and valid
    except (VerificationError, InvalidHashError):
        return False


@dataclass
class _Bucket:
    start: float
    count: int


class LoginLimiter:
    """Fixed windows; bounded cardinality fails closed instead of evicting live keys.

    Keys must use the direct peer address, never untrusted forwarding headers.
    Each process is independently bounded; replicated deployments need a shared limiter.
    """
    def __init__(self, limit: int, window_seconds: int, max_keys: int):
        self.limit, self.window_seconds, self.max_keys = limit, window_seconds, max_keys
        self.buckets: dict[str, _Bucket] = {}
        self._lock = Lock()

    def allow(self, key: str, *, now: float | None = None) -> bool:
        now = monotonic() if now is None else now
        with self._lock:
            self.buckets = {k: v for k, v in self.buckets.items() if now - v.start < self.window_seconds}
            bucket = self.buckets.get(key)
            if bucket is None:
                if len(self.buckets) >= self.max_keys:
                    return False
                self.buckets[key] = _Bucket(now, 1)
                return True
            if bucket.count >= self.limit:
                return False
            bucket.count += 1
            return True
