
import re
from urllib.parse import quote

import xbmc

from resources.lib.core import http_client, kodi, stream_server, streams
from resources.lib.globo import playback
from resources.lib.hbo import account, api, manifest

PLAY_ID_RE = re.compile(r'(show|edit):([0-9a-fA-F-]{36})')
WIDEVINE_UUID = 'edef8ba9-79d6-4ace-a3c8-27dcd51d21ed'


def _is_secure():
    """Whether the device protects the video in hardware, which HBO Max requires above the basic quality."""
    if kodi.setting_bool('hbo_basic_quality', False) or not xbmc.getCondVisibility('System.Platform.Android'):
        return False
    try:
        import xbmcdrm
        session = xbmcdrm.CryptoSession(WIDEVINE_UUID, 'AES/CBC/NoPadding', 'HmacSHA256')
        level = session.GetPropertyString('securityLevel')
    except Exception as exc:
        kodi.log(f'HBO Max: Widevine level unknown: {type(exc).__name__}')
        return False
    kodi.log(f'HBO Max: Widevine {level}')
    return level.upper() == 'L1'


def _local_manifest(url, secure):
    """Address of the adapted manifest in the add-on's own server, or the original one if that fails."""
    try:
        resp = http_client.request('GET', url, headers={'User-Agent': api.USER_AGENT}, timeout=15)
        resp.raise_for_status()
        resp.encoding = 'utf-8'
        return stream_server.publish_manifest(manifest.adapt(resp.text, resp.url, secure)) or url
    except Exception as exc:
        kodi.log_warning(f'HBO Max: manifest not adapted: {type(exc).__name__}: {exc}')
        return url


def _fail(title):
    kodi.resolve_url(kodi.create_list_item(title), succeeded=False)


def play(play_id, title='', live=False):
    title = title or account.NAME
    match = PLAY_ID_RE.fullmatch(play_id or '')
    if not match:
        kodi.notify(kodi.lang(34101), icon='ERROR')
        _fail(title)
        return
    if not api.is_signed_in():
        _fail(title)
        if kodi.yesno_dialog(kodi.lang(35334), heading=account.NAME):
            account.sign_in()
        return
    if not streams.is_widevine_ready(account.NAME):
        _fail(title)
        return

    secure = _is_secure()
    max_height = 2160 if secure and kodi.setting_bool('enable_4k', True) else 1080
    try:
        kind, item_id = match.groups()
        edit_id = api.edit_id_of_show(item_id) if kind == 'show' else item_id
        info = api.playback(edit_id, max_height, secure and kodi.setting_bool('enable_hdr', True), secure)
        url = info['manifest']['url']
        license_url = (((info.get('drm') or {}).get('schemes') or {}).get('widevine') or {}).get('licenseUrl') or ''
    except Exception as exc:
        _fail(title)
        account.report(exc)
        return

    # The manifest of a live event changes all the time, so the player reads it at the source
    if license_url and not live:
        url = _local_manifest(url, secure)
    headers = f'User-Agent={quote(api.USER_AGENT, safe="")}'
    item = kodi.create_list_item(title, meta={'title': title, 'studio': account.NAME}, is_playable=True)
    item.setPath(url)
    item.setContentLookup(False)
    item.setMimeType('application/dash+xml')
    item.setProperty('inputstream', 'inputstream.adaptive')
    item.setProperty('inputstream.adaptive.stream_headers', headers)
    item.setProperty('inputstream.adaptive.manifest_headers', headers)
    playback.apply_fixed_quality(item)
    if license_url:
        streams.apply_widevine(item, license_url, headers)
    kodi.log(f'HBO Max: playing (protected={bool(license_url)}, L1={secure}, live={live})')
    kodi.resolve_url(item, succeeded=True)
