
import contextlib
import hashlib
import json
import sqlite3
import threading
import time

from resources.lib.core import kodi

_LOCK = threading.RLock()
_VALID_TABLE = 'kv_cache'


@contextlib.contextmanager
def _connect():
    """Connection that is closed at the end, so that the file is never left open."""
    kodi.ensure_data_dir()
    conn = sqlite3.connect(kodi.CACHE_FILE, timeout=10)
    try:
        conn.execute(
            f'CREATE TABLE IF NOT EXISTS {_VALID_TABLE} ('
            'cache_key TEXT PRIMARY KEY, '
            'payload TEXT NOT NULL, '
            'created_at INTEGER NOT NULL)'
        )
        yield conn
    finally:
        conn.close()


def make_key(namespace, *parts):
    raw = json.dumps({'ns': namespace, 'parts': parts}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def get(key, max_age_seconds):
    if not max_age_seconds or max_age_seconds <= 0:
        return None
    with _LOCK:
        try:
            with _connect() as conn:
                row = conn.execute(
                    f'SELECT payload, created_at FROM {_VALID_TABLE} WHERE cache_key = ?',
                    (key,),
                ).fetchone()
                if not row:
                    return None
                payload, created_at = row
                if (time.time() - created_at) > max_age_seconds:
                    return None
                return json.loads(payload)
        except Exception as exc:
            kodi.log(f'Cache read error: {exc}')
            return None


def set_value(key, value):
    if value is None:
        return
    try:
        serialized = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        kodi.log(f'Cache serialize error: {exc}')
        return
    with _LOCK:
        try:
            with _connect() as conn:
                conn.execute(
                    f'INSERT OR REPLACE INTO {_VALID_TABLE} (cache_key, payload, created_at) '
                    'VALUES (?, ?, ?)',
                    (key, serialized, int(time.time())),
                )
                conn.commit()
        except Exception as exc:
            kodi.log(f'Cache write error: {exc}')


def delete_key(key):
    with _LOCK:
        try:
            with _connect() as conn:
                conn.execute(f'DELETE FROM {_VALID_TABLE} WHERE cache_key = ?', (key,))
                conn.commit()
        except Exception as exc:
            kodi.log(f'Cache delete error: {exc}')


def clear_all():
    """Empty the cache; the file stays because another add-on call may be using it."""
    with _LOCK:
        try:
            with _connect() as conn:
                conn.execute(f'DELETE FROM {_VALID_TABLE}')
                conn.commit()
        except Exception as exc:
            # A damaged file has to go
            kodi.log(f'Cache clear error: {exc}')
            kodi.delete_file(kodi.CACHE_FILE)
