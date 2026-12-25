"""Sign-in alternatives and sign-out of every account, all reached from the Accounts settings."""

from resources.lib.core import kodi


def _globo_result(is_connected):
    if is_connected:
        kodi.notify(kodi.lang(35300, 'Globo'))
    else:
        kodi.notify(kodi.lang(35013), icon='ERROR')


def _globo_from_phone():
    from resources.lib.globo import qr_login
    if qr_login.start_qr_login():
        _globo_result(True)


def _globo_from_file():
    from resources.lib.globo import auth
    file_path = _browse()
    if file_path:
        _globo_result(auth.import_cookies_file(file_path)[0])


def _globo_from_token():
    from resources.lib.globo import auth
    token = kodi.prompt_input(kodi.lang(35006), hidden=False)
    if token:
        _globo_result(auth.validate_glbid(token)[0])


def _browse():
    return kodi.dialog.browse(1, kodi.lang(35032), 'files', '.txt')


def _import(name, domains, setting_key):
    """Keep the cookies of one service and return the file they came from, or None."""
    from resources.lib.core import streams
    file_path = _browse()
    if not file_path:
        return None
    ok, count = streams.import_cookies_for_provider(file_path, domains, setting_key)
    if not ok:
        kodi.notify(kodi.lang(35315, name), icon='ERROR')
        return None
    kodi.notify(kodi.lang(35316, name, count))
    return file_path


def _sbt_from_file():
    from resources.lib.core import streams
    from resources.lib.sbt import auth as sbt_auth
    file_path = _import('+SBT', 'sbt.com.br', 'sbt_token')
    if file_path:
        sbt_auth.import_cookies(streams.read_cookie_expiry(file_path, 'sbt.com.br', 'refresh_token'))


# Label, service and function
OTHER_SIGN_INS = (
    (35317, 'Globo', _globo_from_phone),
    (35318, 'Globo', _globo_from_file),
    (35319, 'Globo', _globo_from_token),
    (35318, '+SBT', _sbt_from_file),
    (35318, 'Bandplay', lambda: _import('Bandplay', ('bandplay.com', 'band.com.br'), 'band_token')),
    (35318, 'RecordPlus', lambda: _import('RecordPlus', 'recordplus.com', 'record_token')),
)


def other_sign_ins():
    selected = kodi.dialog.select(kodi.lang(35240), [kodi.lang(label, name) for label, name, _ in OTHER_SIGN_INS])
    if selected >= 0:
        OTHER_SIGN_INS[selected][2]()
        kodi.refresh()


def sign_out_globo():
    from resources.lib.globo import auth
    if kodi.yesno_dialog(kodi.lang(35302, 'Globo'), heading='Globo'):
        auth.clear_credentials()
        kodi.notify(kodi.lang(35301, 'Globo'))
        kodi.refresh()


def sign_out_sbt():
    from resources.lib.sbt import auth as sbt_auth
    if kodi.yesno_dialog(kodi.lang(35302, '+SBT'), heading='+SBT'):
        sbt_auth.sign_out()
        kodi.notify(kodi.lang(35301, '+SBT'))
        kodi.refresh()
