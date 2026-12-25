
import json
import socket
import threading
from urllib.parse import urlsplit

from resources.lib.core import cache, config, http_client, kodi

_AUTH_LOCK = threading.RLock()
_SETTINGS_CREDENTIALS = 'globo_session_credentials'
_SETTINGS_USERDATA = 'globo_session_userdata'
_user_api_available = None


def _get_auth_mode():
    # 0 = Free (anonymous), 1 = GLBID Cookie, 2 = Legacy email/password
    return kodi.setting_int('auth_mode', 0)


def _read_json_setting(key):
    raw = kodi.setting(key, '')
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return {}


def _save_session(glbid, user_data):
    kodi.set_setting(_SETTINGS_CREDENTIALS, json.dumps({'GLBID': glbid}))
    kodi.set_setting(_SETTINGS_USERDATA, json.dumps(user_data or {}))


def clear_credentials():
    kodi.set_setting(_SETTINGS_CREDENTIALS, '')
    kodi.set_setting(_SETTINGS_USERDATA, '')
    kodi.set_setting('globoplay_glbid', '')
    kodi.set_setting('auth_mode', '0')
    cache.clear_all()


def get_glbid(allow_login=True):
    """Return active GLBID token or None if browsing in free/anonymous mode."""
    mode = _get_auth_mode()
    if mode == 0:
        return None

    with _AUTH_LOCK:
        if mode == 1:
            token = kodi.setting('globoplay_glbid', '').strip()
            if token:
                return token
            cached = _read_json_setting(_SETTINGS_CREDENTIALS)
            return cached.get('GLBID') or None

        # Mode 2: Legacy email/password fallback
        cached = _read_json_setting(_SETTINGS_CREDENTIALS)
        if cached.get('GLBID'):
            return cached['GLBID']
        if not allow_login:
            return None
        return _legacy_email_login()


def get_user_data():
    return _read_json_setting(_SETTINGS_USERDATA)


def get_user_id():
    return get_user_data().get('globoId', '')


def get_token_and_user_id():
    token = get_glbid()
    if not token:
        return None, ''
    return token, get_user_id()


def is_logged_in():
    return bool(get_glbid(allow_login=False))


def extract_glbid_from_cookies_text(content):
    """Parse Netscape/Mozilla cookies.txt content and return the GLBID value for globo.com."""
    for line in (content or '').splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('#HttpOnly_'):
            line = line[len('#HttpOnly_'):]
        elif line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) >= 7:
            domain, name, value = parts[0], parts[5], parts[6]
            if name == 'GLBID' and 'globo.com' in domain and value.strip():
                return value.strip()
    return _extract_glbid(content)


def import_cookies_file(file_path):
    """Read a local cookies.txt file via Kodi VFS and validate its GLBID token."""
    try:
        import xbmcvfs
        fh = xbmcvfs.File(file_path, 'r')
        try:
            content = fh.read()
        finally:
            fh.close()
        token = extract_glbid_from_cookies_text(content)
        if not token:
            return False, {}
        return validate_glbid(token)
    except Exception as exc:
        kodi.log_error(f'Error importing cookies file: {exc}')
        return False, {}


def _extract_glbid(raw_value):
    """Accept raw GLBID value or full Cookie header string (e.g. 'GLBID=abc; ...')."""
    text = (raw_value or '').strip().strip('"').strip("'")
    if 'GLBID=' in text:
        part = text.split('GLBID=', 1)[1]
        text = part.split(';', 1)[0].strip()
    return text


def _is_host_available(url):
    """Resolve the host once: cocoon.globo.com left the DNS and each attempt only delayed the menus."""
    global _user_api_available
    if kodi.get_proxy_dict():
        return True
    if _user_api_available is None:
        try:
            socket.getaddrinfo(urlsplit(url).hostname, 443)
            _user_api_available = True
        except OSError as exc:
            _user_api_available = False
            kodi.log(f'{urlsplit(url).hostname} unavailable: {exc}')
    return _user_api_available


def _authorization_status(token, service_id):
    """Ask login.globo.com about one service; return the HTTP status, or 0 without an answer."""
    try:
        response = http_client.request(
            'HEAD',
            config.AUTH_CHECK_URL.format(service_id=service_id),
            headers={'glbid': token, 'User-Agent': config.STREAM_USER_AGENT},
        )
        kodi.log(f'login auth HEAD sid={service_id} HTTP {response.status_code}')
        return response.status_code
    except Exception as exc:
        kodi.log(f'login auth HEAD failed for {service_id}: {exc}')
        return 0


def _validate_without_user_api(token):
    """Accept the token unless login.globo.com explicitly refuses it; playback still has the final say."""
    if _authorization_status(token, config.CadunServices.LOGGED_ONLY) == 401:
        return False, {}
    user_data = get_user_data()
    _save_session(token, user_data)
    kodi.set_setting('globoplay_glbid', token)
    kodi.set_setting('auth_mode', '1')
    return True, user_data


def validate_glbid(glbid):
    """Validate a GLBID cookie against cocoon user/logged endpoint."""
    token = _extract_glbid(glbid)
    if not token:
        return False, {}

    if not _is_host_available(config.USER_LOGGED_URL):
        return _validate_without_user_api(token)

    try:
        response = http_client.request(
            'POST',
            config.USER_LOGGED_URL,
            headers={
                'Origin': config.GLOBOPLAY_HOME_URL.rstrip('/'),
                'Cookie': f'GLBID={token}',
                'User-Agent': config.DEFAULT_USER_AGENT,
            },
        )
        if not response.ok:
            kodi.log_error(f'GLBID validation HTTP {response.status_code}')
            return False, {}
        data = response.json()
        is_ok = data.get('status') == 'authorized' or bool(data.get('globoId'))
        if is_ok:
            _save_session(token, data)
            kodi.set_setting('globoplay_glbid', token)
            kodi.set_setting('auth_mode', '1')
        return is_ok, data
    except Exception as exc:
        kodi.log_error(f'Error validating GLBID: {exc}')
        return False, {}


def check_service(service_id, bypass_cache=False):
    """Check whether the logged-in account is authorized for a given CADUN service ID."""
    if not service_id:
        return True

    token = get_glbid(allow_login=False)
    if not token:
        return False

    sid = str(service_id)
    cache_key = cache.make_key('service_auth', token[-12:], sid)
    if not bypass_cache:
        cached = cache.get(cache_key, max_age_seconds=6 * 3600)
        if cached is not None:
            return bool(cached.get('allowed', False))

    allowed = False
    # 1. Try cocoon user/logged?servico_id=<id>
    if _is_host_available(config.USER_LOGGED_URL):
        try:
            url = f'{config.USER_LOGGED_URL}?servico_id={sid}'
            response = http_client.request(
                'POST',
                url,
                headers={
                    'Origin': config.GLOBOPLAY_HOME_URL.rstrip('/'),
                    'Cookie': f'GLBID={token}',
                    'User-Agent': config.DEFAULT_USER_AGENT,
                },
            )
            if response.ok:
                data = response.json()
                allowed = data.get('status') == 'authorized'
                kodi.log(f'cocoon auth sid={sid} status={data.get("status")} allowed={allowed}')
                if data.get('globoId'):
                    _save_session(token, data)
            else:
                kodi.log(f'cocoon auth sid={sid} HTTP {response.status_code}')
        except Exception as exc:
            kodi.log_error(f'cocoon auth check failed for {sid}: {exc}')

    # 2. Fallback: login.globo.com/api/authorization/<id>
    if not allowed:
        allowed = _authorization_status(token, sid) == 200

    # Only cache positive authorizations long-term so temporary failures don't hide channels
    if allowed:
        cache.set_value(cache_key, {'allowed': True})
    return allowed


def get_authorized_services(service_ids):
    if not service_ids:
        return set()
    normalized = {str(sid) for sid in service_ids if sid}
    if kodi.setting_bool('ignore_channel_authorization', False):
        return normalized
    token = get_glbid(allow_login=False)
    if not token:
        return set()
    return {sid for sid in normalized if check_service(sid)}


def is_subscribed():
    return check_service(config.CadunServices.GLOBOPLAY_SUBSCRIBER)


def get_service_name(service_id):
    try:
        sid = int(service_id)
    except (TypeError, ValueError):
        return 'Globoplay'
    return config.CadunServices.NAMES.get(sid, 'Globoplay')


def _legacy_email_login():
    """Optional legacy login path (GloboID/2FA may require GLBID cookie mode instead)."""
    username = kodi.setting('globoplay_username', '').strip()
    password = kodi.setting('globoplay_password', '')
    if not username or not password:
        kodi.notify(kodi.lang(32003), icon='ERROR')
        return None

    payload = {
        'payload': {
            'email': username,
            'password': password,
            'serviceId': config.CadunServices.LOGGED_ONLY,
        }
    }
    headers = {
        'Content-Type': 'application/json; charset=UTF-8',
        'Accept': 'application/json',
        'User-Agent': config.DEFAULT_USER_AGENT,
    }
    try:
        response = http_client.request('POST', config.LEGACY_AUTH_URL, json=payload, headers=headers)
        glbid = response.cookies.get('GLBID')
        if response.ok and glbid:
            _, user_data = validate_glbid(glbid)
            _save_session(glbid, user_data)
            return glbid

        if response.status_code == 404:
            kodi.notify(kodi.lang(35328), icon='WARNING', time_ms=6000)
            kodi.log_error(f'Legacy auth endpoint removed (404): {config.LEGACY_AUTH_URL}')
            return None

        try:
            msg = response.json().get('userMessage') or kodi.lang(32003)
        except Exception:
            msg = kodi.lang(32003)
        kodi.notify(msg, icon='ERROR')
        kodi.log_error(f'Legacy auth failed ({response.status_code}): {msg}')
        return None
    except Exception as exc:
        kodi.log_error(f'Legacy auth exception: {exc}')
        kodi.notify(kodi.lang(35311, 'Globo'), icon='ERROR')
        return None
