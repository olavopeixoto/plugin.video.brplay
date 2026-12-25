"""+SBT account: sign-in screens, profiles and the personal lists. The tokens live in session.py."""

import time

from resources.lib.core import cache, config, http_client, kodi
from resources.lib.sbt import session
from resources.lib.ui import code_login

SBT_REFERER = session.REFERER
SBT_ORIGIN = session.ORIGIN
SIGN_IN_ADDRESS = 'conta.sbt.com.br/entrar'
WARNING_INTERVAL_SECONDS = 24 * 3600
USER_INFO_KEY = cache.make_key('sbt_auth', 'user_info')


def _profile_headers(token, profile_id=''):
    headers = {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'pt-BR',
        'Authorization': f'Bearer {token}',
        'X-App-Type': 'web',
        'Origin': SBT_ORIGIN,
        'Referer': SBT_REFERER,
    }
    if profile_id:
        headers['profile-id'] = str(profile_id)
    return headers


def _profile_request(method, path, require_profile=False, payload=None):
    """Call the profile API, renewing the token once on 401; return the response or None."""
    token = session.access_token()
    if not token:
        kodi.log(f'+SBT profile API: no valid token for {path}')
        return None
    profile_id = get_active_profile_id(auto_select=require_profile) if require_profile else ''
    if require_profile and not profile_id:
        kodi.log(f'+SBT profile API: no active profile for {path}')
        return None

    cfg = session.sso_config()
    url = f"{cfg['profile_api_url']}{path}"
    try:
        resp = http_client.request(
            method,
            url,
            headers=_profile_headers(token, profile_id=profile_id),
            json=payload,
            timeout=12,
        )
        if resp.status_code == 401:
            kodi.log(f'+SBT profile API 401 on {path}; renewing the token')
            new_token = session.access_token(rejected=token)
            if new_token:
                resp = http_client.request(
                    method,
                    url,
                    headers=_profile_headers(new_token, profile_id=profile_id),
                    json=payload,
                    timeout=12,
                )
        if resp.ok:
            return resp
        kodi.log(f'+SBT profile API HTTP {resp.status_code} for {path}')
    except Exception as exc:
        kodi.log(f'+SBT profile API failed for {path}: {exc}')
    return None


def _profile_get(path, require_profile=False):
    resp = _profile_request('GET', path, require_profile=require_profile)
    try:
        return resp.json() if resp is not None else None
    except ValueError:
        kodi.log(f'+SBT profile API: invalid response for {path}')
        return None


def can_sync_progress():
    """True when the user already picked a profile and the login works."""
    return bool(get_active_profile_id(auto_select=False)) and session.check() == session.CONNECTED


def save_continue_watching(entry):
    """Send one playback position to the active profile, as the +SBT web player does."""
    return _profile_request('POST', '/continue-watching', require_profile=True, payload=entry) is not None


def status_text(state):
    if state == session.CONNECTED:
        until = session.valid_until()
        return kodi.lang(35360, time.strftime('%d/%m/%Y', time.localtime(until))) if until else kodi.lang(35361)
    return {
        session.NONE: kodi.lang(35362),
        session.EXPIRED: kodi.lang(35363),
        session.OFFLINE: kodi.lang(35364),
    }[state]


def unavailable_message():
    """Explain why the personal lists could not be loaded."""
    state = session.check()
    if state in (session.NONE, session.EXPIRED):
        return kodi.lang(35370, '+SBT', status_text(state))
    return kodi.lang(35311, '+SBT')


def show_account_status():
    """Check the account with +SBT; offer to sign in when there is no working login."""
    state = session.check()
    if state == session.CONNECTED:
        profile = get_active_profile()['name'] or kodi.lang(35366)
        kodi.ok_dialog('+SBT', kodi.lang(35365, status_text(state), profile))
    elif state == session.OFFLINE:
        kodi.log_warning(f'+SBT: account check failed: {session.last_error() or "no details"}')
        kodi.ok_dialog('+SBT', kodi.lang(35367))
    elif kodi.yesno_dialog(kodi.lang(35368, status_text(state)), heading='+SBT'):
        sign_in()


def _request_code():
    code, lifetime = session.request_code()
    return code, lifetime, code


def sign_in():
    """Sign in with the code +SBT offers to TVs, which gives Kodi a login of its own."""
    try:
        result = code_login.run(kodi.lang(35305, '+SBT'), SIGN_IN_ADDRESS, _request_code, session.poll_code)
    except Exception as exc:
        kodi.log_warning(f'+SBT: code sign-in failed: {type(exc).__name__}: {exc}')
        kodi.notify(kodi.lang(35304, '+SBT'), icon='ERROR', time_ms=6000)
        return False
    if result == code_login.TIMED_OUT:
        kodi.notify(kodi.lang(35303, '+SBT'), icon='WARNING')
    if result != code_login.CONFIRMED:
        return False
    _finish_sign_in()
    return True


def sign_out():
    session.clear()
    cache.delete_key(USER_INFO_KEY)


def import_cookies(refresh_expires=0):
    """Use the cookies.txt that was just imported and tell whether +SBT accepts it."""
    session.adopt_setting(refresh_expires=refresh_expires, force=True)
    if session.check() == session.CONNECTED:
        _finish_sign_in()
    else:
        kodi.ok_dialog('+SBT', kodi.lang(35369, status_text(session.check())))


def _finish_sign_in():
    cache.delete_key(USER_INFO_KEY)
    if get_active_profile()['id']:
        kodi.notify(kodi.lang(35300, '+SBT'))
    elif len(get_profiles()) > 1:
        choose_profile()
    else:
        get_active_profile_id()
        kodi.notify(kodi.lang(35300, '+SBT'))


def warn_if_login_expired(state):
    """Notify at most once a day that the user has to sign in again."""
    now = time.time()
    if state != session.EXPIRED or now - float(session.load().get('warned_at') or 0) < WARNING_INTERVAL_SECONDS:
        return
    session.update(warned_at=int(now))
    kodi.notify(kodi.lang(35370, '+SBT', status_text(state)), icon='WARNING', time_ms=6000)


def get_user_info(force_refresh=False):
    """Fetch +SBT account object including all profiles."""
    if not force_refresh:
        cached = cache.get(USER_INFO_KEY, 600)
        if isinstance(cached, dict) and cached.get('profiles'):
            return cached
    data = _profile_get('/user', require_profile=False)
    if isinstance(data, dict) and data.get('profiles'):
        cache.set_value(USER_INFO_KEY, data)
        return data
    return None


def get_profiles(force_refresh=False):
    user = get_user_info(force_refresh=force_refresh)
    if not isinstance(user, dict):
        return []
    profiles = user.get('profiles') or []
    return [p for p in profiles if isinstance(p, dict) and p.get('_id')]


def get_active_profile():
    stored = session.load()
    pid = str(stored.get('profile_id') or '').strip()
    pname = str(stored.get('profile_name') or '').strip()
    is_kids = bool(stored.get('profile_kids', False))
    return {'id': pid, 'name': pname, 'is_kids': is_kids}


def get_active_profile_id(auto_select=True):
    active = get_active_profile()
    if active['id']:
        return active['id']
    if not auto_select:
        return ''
    user = get_user_info()
    if not isinstance(user, dict):
        return ''
    profiles = user.get('profiles') or []
    default_id = str(user.get('defaultProfileId') or '')
    chosen = None
    for p in profiles:
        if isinstance(p, dict) and str(p.get('_id') or '') == default_id:
            chosen = p
            break
    if not chosen and profiles and isinstance(profiles[0], dict):
        chosen = profiles[0]
    if chosen:
        set_active_profile(chosen)
        return str(chosen.get('_id') or '')
    return ''


def set_active_profile(profile_obj):
    if not isinstance(profile_obj, dict):
        return
    pid = str(profile_obj.get('_id') or '').strip()
    pname = str(profile_obj.get('name') or kodi.lang(35371, 1)).strip()
    is_kids = str(profile_obj.get('profileType') or '').strip().lower() == 'kids'
    session.update(profile_id=pid, profile_name=pname, profile_kids=is_kids)


def choose_profile():
    """Prompt the user to pick one of their +SBT account profiles."""
    profiles = get_profiles(force_refresh=True)
    if not profiles:
        kodi.ok_dialog('+SBT', unavailable_message())
        return False

    active_id = get_active_profile()['id']
    labels = []
    preselect = 0
    for idx, prof in enumerate(profiles):
        pid = str(prof.get('_id') or '')
        name = str(prof.get('name') or kodi.lang(35371, idx + 1))
        ptype = kodi.lang(35372) if str(prof.get('profileType') or '').lower() == 'kids' else kodi.lang(35373)
        label = f'{name} - {ptype}'
        if pid == active_id:
            preselect = idx
            label = kodi.lang(35374, label)
        labels.append(label)

    selected = kodi.dialog.select(kodi.lang(35245), labels, preselect=preselect)
    if selected < 0 or selected >= len(profiles):
        return False

    chosen = profiles[selected]
    set_active_profile(chosen)
    kodi.notify(kodi.lang(35375, '+SBT', get_active_profile()['name']))
    kodi.refresh()
    return True


def _extract_profile_list(data, label):
    if data is None:
        return None
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ('data', 'items', 'results'):
            if isinstance(data.get(key), list):
                return data[key]
        kodi.log(f'+SBT {label}: unexpected format, keys={list(data.keys())}')
    return []


def get_continue_watching():
    """Return raw list of continue-watching items, or None if unauthenticated/failed."""
    data = _profile_get('/continue-watching/list', require_profile=True)
    return _extract_profile_list(data, 'continue-watching')


def get_my_list():
    """Return raw list of my-list items, or None if unauthenticated/failed."""
    data = _profile_get('/my-list', require_profile=True)
    return _extract_profile_list(data, 'my-list')
