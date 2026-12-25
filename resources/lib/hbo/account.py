"""HBO Max account: sign-in with a code, profiles and sign-out."""

import uuid

from resources.lib.core import kodi
from resources.lib.hbo import api
from resources.lib.ui import code_login

NAME = 'HBO Max'
SIGN_IN_ADDRESS = 'hbomax.com/signin'
SIGN_IN_QR = 'https://auth.hbomax.com/link-sign-in?qr=true'
CODE_SECONDS = 600


def _request_code():
    client = api.Client(str(uuid.uuid4())).open()
    data = client.request('POST', '/authentication/linkDevice/initiate', payload={})
    return data['data']['attributes']['linkingCode'], CODE_SECONDS, client


def _poll(client):
    try:
        data = client.request('POST', '/authentication/linkDevice/login', payload={})
    except api.HboError as exc:
        kodi.log(f'HBO Max: code refused: {exc.code}')
        return None
    except Exception as exc:
        # The connection failed for a moment; the code is still good
        kodi.log(f'HBO Max: no answer about the code: {type(exc).__name__}')
        return False
    if not data:
        return False
    client.token = data['data']['attributes']['token']
    api.update_session(device_id=client.device_id, token=client.token, profile_name='')
    return True


def sign_in():
    try:
        result = code_login.run(kodi.lang(35305, NAME), SIGN_IN_ADDRESS, _request_code, _poll, qr_url=SIGN_IN_QR)
    except Exception as exc:
        kodi.log_warning(f'HBO Max: code sign-in failed: {type(exc).__name__}: {exc}')
        kodi.notify(kodi.lang(35304, NAME), icon='ERROR', time_ms=6000)
        return False
    if result == code_login.TIMED_OUT:
        kodi.notify(kodi.lang(35303, NAME), icon='WARNING')
    if result != code_login.CONFIRMED:
        return False
    kodi.notify(kodi.lang(35300, NAME))
    choose_profile()
    return True


def sign_out():
    if not kodi.yesno_dialog(kodi.lang(35302, NAME), heading=NAME):
        return
    if api.is_signed_in():
        try:
            api.request('POST', '/logout', payload={})
        except Exception as exc:
            kodi.log(f'HBO Max: sign-out not confirmed: {type(exc).__name__}')
    api.clear_session()
    kodi.notify(kodi.lang(35301, NAME))
    kodi.refresh()


def choose_profile():
    if not api.is_signed_in():
        if kodi.yesno_dialog(kodi.lang(35333), heading=NAME) and sign_in():
            kodi.refresh()
        return
    try:
        user = api.resolve(api.request('GET', '/users/me'))
        profiles = api.resolve(api.request('GET', '/users/me/profiles'))
    except Exception as exc:
        report(exc)
        return
    current = next((i for i, entry in enumerate(profiles) if entry['id'] == user.get('selectedProfileId')), -1)
    chosen = 0
    if len(profiles) > 1:
        labels = [
            kodi.lang(35332, entry.get('profileName', '')) if entry.get('pinRestricted') else entry.get('profileName', '')
            for entry in profiles
        ]
        chosen = kodi.dialog.select(kodi.lang(35330), labels, preselect=current)
    if chosen < 0 or chosen >= len(profiles):
        return
    profile = profiles[chosen]
    if chosen != current:
        attributes = {'selectedProfileId': profile['id']}
        if profile.get('pinRestricted'):
            attributes['profilePin'] = kodi.prompt_input(kodi.lang(35331), hidden=True).strip()
            if not attributes['profilePin']:
                return
        payload = {'data': {'attributes': attributes, 'id': user['id'], 'type': 'user'}}
        try:
            api.request('POST', '/users/me/profiles/switchProfile', payload=payload)
        except Exception as exc:
            report(exc)
            return
    api.update_session(profile_name=profile.get('profileName', ''))
    kodi.refresh()


def report(exc):
    """Show the reason why HBO Max refused a request."""
    kodi.log_warning(f'HBO Max: {type(exc).__name__}: {getattr(exc, "code", "")} {exc}')
    code = getattr(exc, 'code', '')
    if isinstance(exc, api.SignInNeeded):
        message = kodi.lang(35335)
    elif 'missingpackage' in code:
        message = kodi.lang(35336)
    elif isinstance(exc, api.HboError):
        message = kodi.lang(35337, exc)
    else:
        message = kodi.lang(35311, NAME)
    kodi.ok_dialog(NAME, message)
