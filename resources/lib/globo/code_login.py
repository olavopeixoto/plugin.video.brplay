"""Globo sign-in with a code confirmed on another device, which gives Kodi a GLBID of its own."""


from resources.lib.core import config, http_client, kodi
from resources.lib.globo import auth
from resources.lib.ui import code_login

API = 'https://login.globo.com/api/device'
ADDRESS = 'globoplay.globo.com/ativar'
# The page asks to confirm "TV <name> detectada": a space leaves only "TV", and an empty name is refused
DEVICE_NAME = ' '
# Lifetime observed for the codes
CODE_SECONDS = 295


def _post(path, payload):
    return http_client.request(
        'POST', f'{API}/{path}/for/{config.CadunServices.LOGGED_ONLY}', json=payload, timeout=8, retry=False,
        headers={'User-Agent': config.DEFAULT_USER_AGENT, 'Accept': 'application/json'},
        params={'with_cookie': 1} if path == 'auth-with-token' else None,
    )


def request_code():
    resp = _post('request-login', {'product_name': 'Globoplay', 'device_name': DEVICE_NAME})
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if not resp.ok or not data.get('user_code') or not data.get('token'):
        raise RuntimeError(f'HTTP {resp.status_code}')
    return str(data['user_code']), CODE_SECONDS, str(data['token'])


def _read_glbid(resp):
    glbid = next((cookie.value for cookie in resp.cookies if cookie.name == 'GLBID'), '')
    if not glbid:
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if isinstance(data, dict):
            glbid = next((value for key, value in data.items() if key.lower() == 'glbid'), '')
    return str(glbid or '').strip('"')


def _poll(token):
    try:
        resp = _post('auth-with-token', {'token': token})
    except Exception as exc:
        kodi.log(f'Globo: code check failed: {type(exc).__name__}')
        return False
    if not resp.ok:
        # 401 while nobody confirms; anything else may be a passing failure and the code expires by itself
        return False
    glbid = _read_glbid(resp)
    if not glbid:
        # Names only, never values: enough to understand a change in the answer
        names = [cookie.name for cookie in resp.cookies]
        raise RuntimeError(f'confirmed without GLBID (HTTP {resp.status_code}, cookies {names})')
    is_valid, _ = auth.validate_glbid(glbid)
    if not is_valid:
        raise RuntimeError('new session refused')
    return True


def sign_in():
    """Return True when the account is connected; tell the user otherwise."""
    try:
        result = code_login.run(kodi.lang(35305, 'Globo'), ADDRESS, request_code, _poll)
    except Exception as exc:
        kodi.log_warning(f'Globo: code sign-in failed: {type(exc).__name__}: {exc}')
        kodi.notify(kodi.lang(35304, 'Globo'), icon='ERROR', time_ms=6000)
        return False
    if result == code_login.TIMED_OUT:
        kodi.notify(kodi.lang(35303, 'Globo'), icon='WARNING')
    return result == code_login.CONFIRMED
