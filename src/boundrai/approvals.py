"""Durable, single-use grants. Credentials and reviewer identity live at the host boundary."""

import hashlib
import sqlite3
import secrets
import threading


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class ApprovalStore:
    def __init__(self, path=":memory:"):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
        self._db.execute("PRAGMA busy_timeout=10000")
        if path != ":memory:":
            self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""CREATE TABLE IF NOT EXISTS approvals (
          token_hash TEXT PRIMARY KEY, namespace TEXT NOT NULL,
          fingerprint TEXT NOT NULL, expires REAL NOT NULL,
          approved_by TEXT, consumed INTEGER NOT NULL DEFAULT 0
        )""")
        self._db.commit()

    def create(self, namespace, fingerprint, expires):
        token = secrets.token_urlsafe(24)
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO approvals(token_hash,namespace,fingerprint,expires) VALUES (?,?,?,?)",
                (_hash(token), namespace, fingerprint, expires),
            )
        return token

    def approve(self, token, namespace, reviewer, now):
        if not isinstance(token, str):
            return False
        with self._lock, self._db:
            row = self._db.execute(
                """UPDATE approvals SET approved_by=?
              WHERE token_hash=? AND namespace=? AND consumed=0 AND approved_by IS NULL AND expires>?""",
                (reviewer, _hash(token), namespace, now),
            )
            return row.rowcount == 1

    def consume(self, token, namespace, fingerprint, now):
        if not isinstance(token, str):
            return False
        # Single UPDATE is atomic across concurrent SQLite connections/processes.
        with self._lock, self._db:
            row = self._db.execute(
                """UPDATE approvals SET consumed=1
              WHERE token_hash=? AND namespace=? AND fingerprint=? AND expires>?
              AND approved_by IS NOT NULL AND consumed=0""",
                (_hash(token), namespace, fingerprint, now),
            )
            return row.rowcount == 1

    def close(self):
        with self._lock:
            self._db.close()
