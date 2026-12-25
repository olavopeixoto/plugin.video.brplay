"""+SBT login: stored tokens, their renewal and the sign-in code used by TVs.

The server replaces the refresh token on every use and refuses the previous one. That is why every
change to the file happens under a lock shared by all add-on calls, and a renewal is never resent.
"""

import base64
import contextlib
import hashlib
import json
import os
import re
import time
from urllib.parse import unquote

import xbmc

from resources.lib.core import config, http_client, kodi

SSO_BASE = 'https://auth.sbt.com.br/api'
SSO_ORIGIN = 'MAISSBT'
DEFAULT_SSO_X_AUTH_TOKEN = 'bc5661efc3b086361a7161028bc2fe9015246f4b3b97e523843caab326cafe16'
REFERER = 'https://mais.sbt.com.br/'
ORIGIN = 'https://mais.sbt.com.br'

SESSION_FILENAME = 'sbt_session.json'
# Lifetime observed for the refresh token, used when the token itself does not carry an expiry date
REFRESH_TOKEN_LIFETIME = 90 * 24 * 3600
KEEP_ALIVE_SECONDS = 24 * 3600
# After a failure that is not a refusal (no internet, server down), wait before asking again
RETRY_SECONDS = 60
REQUEST_TIMEOUT = 8
LOCK_WAIT_SECONDS = 12
# Longer than any renewal: a lock this old was left behind by a call that Kodi killed
LOCK_STALE_SECONDS = 40

NONE, CONNECTED, EXPIRED, OFFLINE = 'none', 'connected', 'expired', 'offline'


def _path():
    kodi.ensure_data_dir()
    return os.path.join(kodi.DATA_PATH, SESSION_FILENAME)


@contextlib.contextmanager
def _lock():
    """Let one add-on call at a time change the session; yields False when the wait was too long."""
    path = _path() + '.lock'
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    owned = False
    while not owned:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            owned = True
        except OSError:
            # Windows reports PermissionError, not FileExistsError, while the file is being deleted
            with contextlib.suppress(OSError):
                if abs(time.time() - os.path.getmtime(path)) > LOCK_STALE_SECONDS:
                    os.remove(path)
                    continue
            if time.monotonic() > deadline or kodi.monitor.waitForAbort(0.1):
                break
    try:
        yield owned
    finally:
        if owned:
            with contextlib.suppress(OSError):
                os.remove(path)


def load():
    for _ in range(5):
        try:
            with open(_path(), encoding='utf-8') as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except PermissionError:
            time.sleep(0.05)  # being replaced by another call
        except (OSError, ValueError) as exc:
            kodi.log_warning(f'+SBT: unreadable session: {type(exc).__name__}')
            return {}
    return {}


def _save(data):
    """Replace the file in one step, so a call that is interrupted never leaves half a session."""
    path = _path()
    with open(f'{path}.tmp', 'w', encoding='utf-8') as handle:
        json.dump(data, handle, ensure_ascii=False)
    for attempt in range(20):
        try:
            os.replace(f'{path}.tmp', path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)  # Windows refuses while another call reads the file


def update(**changes):
    """Change some fields, keeping what other calls saved meanwhile."""
    with _lock():
        _save({**load(), **changes})


# Tokens

def _claims(token):
    try:
        payload = token.split('.')[1]
        data = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
        return data if isinstance(data, dict) else {}
    except (AttributeError, IndexError, ValueError):
        return {}


def _claim_time(token, name):
    try:
        return int(_claims(token).get(name) or 0)
    except (TypeError, ValueError):
        return 0


def _is_valid(token, margin_seconds=300):
    if not _claims(token):
        return False
    expires = _claim_time(token, 'exp')
    return not expires or expires > time.time() + margin_seconds


def _token_fields(access, refresh, refresh_expires=0):
    """Session fields for a pair of tokens the server has just accepted or the user has just given."""
    return {
        'access_token': access,
        'refresh_token': refresh,
        'refresh_expires': _claim_time(refresh, 'exp') or int(refresh_expires or 0),
        'renewed_at': _claim_time(refresh, 'iat') or int(time.time()),
        'refresh_rejected': False,
        'retry_after': 0,
        'last_error': '',
    }


def _account_id(session):
    return str(_claims(session.get('access_token') or '').get('id') or '')


def _with_new_login(session, fields):
    """Merge a new login; the chosen profile stays only when the account is the same."""
    result = {**session, **fields, 'warned_at': 0}
    account = _account_id(fields)
    if account:
        known = session.get('account_id') or _account_id(session)
        if known and known != account:
            result.update(profile_id='', profile_name='', profile_kids=False)
        result['account_id'] = account
    return result


# Tokens imported from cookies.txt or typed in the settings

def _cookie_value(raw, name):
    match = re.search(rf'(?:^|[;\s]){re.escape(name)}=([^;\s]+)', raw)
    return unquote(match.group(1)).strip('"') if match else ''


def _find_jwt(raw):
    match = re.search(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', raw)
    return match.group(0) if match else ''


def _setting_fingerprint():
    raw = kodi.setting('sbt_token', '').strip()
    return hashlib.sha256(raw.encode('utf-8')).hexdigest() if raw else ''


def adopt_setting(refresh_expires=0, force=False):
    """Use the tokens in the settings: once per change, or again when the user imports them again."""
    raw = kodi.setting('sbt_token', '').strip()
    fingerprint = _setting_fingerprint()
    if not raw or (not force and load().get('setting_fingerprint') == fingerprint):
        return False
    refresh = _cookie_value(raw, 'refresh_token')
    access = _find_jwt(_cookie_value(raw, 'access_token'))
    if not access and not refresh:
        access = _find_jwt(raw)
    if not access and not refresh:
        return False
    with _lock():
        current = load()
        if not force and current.get('setting_fingerprint') == fingerprint:
            return False
        session = _with_new_login(current, _token_fields(access, refresh, refresh_expires))
        session['setting_fingerprint'] = fingerprint
        _save(session)
    return True


def clear():
    """Forget the account. The token still in the settings is not taken again."""
    with _lock():
        _save({'setting_fingerprint': _setting_fingerprint()})


# Requests to the login server

def sso_config():
    from resources.lib.sbt import vod as sbt_vod

    meta = sbt_vod._get_metadata()
    return {
        'sso_url': (meta.get('sso_url') or SSO_BASE).rstrip('/'),
        'x_auth_token': meta.get('sso_auth_token') or DEFAULT_SSO_X_AUTH_TOKEN,
        'profile_api_url': meta['profile_api_url'],
    }


def _sso_request(method, path, cfg, payload=None):
    headers = {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'pt-BR',
        'Origin': ORIGIN,
        'Referer': REFERER,
        'Origin-SBT': SSO_ORIGIN,
        'X-Auth-Token': f"Bearer {cfg['x_auth_token']}",
    }
    return http_client.request(
        method, f"{cfg['sso_url']}/v1/{path}", headers=headers, json=payload, timeout=REQUEST_TIMEOUT, retry=False
    )


def _json(resp):
    try:
        data = resp.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _read_tokens(data):
    nested = data.get('data')
    for source in (data, nested if isinstance(nested, dict) else {}):
        access = source.get('accessToken') or source.get('access_token')
        if access:
            return str(access), str(source.get('refreshToken') or source.get('refresh_token') or '')
    return '', ''


def _request_renewal(refresh_token, cfg):
    """Return (session fields, error, refused) for one use of the refresh token."""
    try:
        resp = _sso_request('POST', 'user/token', cfg, {'token': refresh_token})
    except Exception as exc:
        return None, type(exc).__name__, False
    data = _json(resp)
    if resp.ok:
        access, refresh = _read_tokens(data)
        if access:
            fields = _token_fields(access, refresh or refresh_token, time.time() + REFRESH_TOKEN_LIFETIME)
            fields['renewed_at'] = int(time.time())
            return fields, '', False
        return None, f'HTTP {resp.status_code} without a token in the response', False
    code = re.sub(r'[^A-Za-z0-9_-]', '', str(data.get('code') or ''))[:60]
    # Only an answer about this token ends the login; a firewall or an outage may pass
    refused = resp.status_code in (400, 401) and bool(code)
    return None, f'HTTP {resp.status_code} {code}'.strip(), refused


def _renew(is_done):
    """Renew under the lock, unless is_done(session) shows that another call already did it."""
    cfg = sso_config()
    with _lock() as owned:
        session = load()
        if is_done(session):
            return session.get('access_token') or ''
        refresh = session.get('refresh_token') or ''
        if not owned or not refresh or session.get('refresh_rejected'):
            return ''
        if 0 < float(session.get('retry_after') or 0) - time.time() <= RETRY_SECONDS:
            return ''
        fields, error, refused = _request_renewal(refresh, cfg)
        if fields:
            _save({**session, **fields})
            kodi.log('+SBT: session renewed')
            return fields['access_token']
        kodi.log_warning(f'+SBT: session renewal failed: {error}')
        session['last_error'] = error
        if refused:
            session.update(refresh_rejected=True, access_token='')
        else:
            session['retry_after'] = int(time.time()) + RETRY_SECONDS
        _save(session)
        return ''


def access_token(rejected=''):
    """Return a usable access token or ''; pass the one the server has just refused to replace it."""
    adopt_setting()

    def usable(session):
        token = session.get('access_token') or ''
        return token != rejected and _is_valid(token)

    session = load()
    if usable(session):
        return session['access_token']
    if session.get('refresh_token'):
        return _renew(usable)
    if rejected and session.get('access_token') == rejected:
        update(access_token='', refresh_rejected=True)
    return ''


def keep_alive():
    """Renew once a day, so the login does not run out while +SBT is not being used."""
    adopt_setting()

    def recent(session):
        return time.time() - float(session.get('renewed_at') or 0) < KEEP_ALIVE_SECONDS

    session = load()
    if session.get('refresh_token') and not session.get('refresh_rejected') and not recent(session):
        _renew(recent)


def check():
    """Return the real state of the login, renewing it first when needed."""
    if access_token():
        return CONNECTED
    session = load()
    if session.get('refresh_rejected'):
        return EXPIRED
    refresh = session.get('refresh_token')
    if refresh:
        expires = int(session.get('refresh_expires') or 0)
        return EXPIRED if expires and expires < time.time() else OFFLINE
    return EXPIRED if session.get('access_token') else NONE


def valid_until():
    session = load()
    if session.get('refresh_token'):
        return int(session.get('refresh_expires') or 0)
    return _claim_time(session.get('access_token') or '', 'exp')


def last_error():
    return load().get('last_error') or ''


# Sign-in with the code shown on the TV

def request_code():
    """Ask for a sign-in code; return (code, seconds it lasts)."""
    version = (xbmc.getInfoLabel('System.BuildVersion') or '').split(' ')[0] or '20'
    device = {'userAgent': config.DEFAULT_USER_AGENT, 'os': 'Kodi', 'osVersion': version, 'deviceModel': 'Kodi'}
    resp = _sso_request('POST', 'ctv/code', sso_config(), device)
    data = _json(resp)
    if not resp.ok or not data.get('code'):
        raise RuntimeError(f'HTTP {resp.status_code}')
    return str(data['code']), int(data.get('ttl') or 300)


def poll_code(code):
    """Return True when the user confirmed the code (and save the login), None when it is no longer valid."""
    try:
        resp = _sso_request('GET', f'ctv/code/{code}', sso_config())
    except Exception as exc:
        kodi.log(f'+SBT: code check failed: {type(exc).__name__}')
        return False
    if resp.status_code in (400, 403, 404, 410):
        return None
    access, refresh = _read_tokens(_json(resp)) if resp.ok else ('', '')
    if not access:
        return False
    with _lock():
        session = _with_new_login(load(), _token_fields(access, refresh))
        # Cookies left in the settings belong to the previous login
        session['setting_fingerprint'] = _setting_fingerprint()
        _save(session)
    return True
