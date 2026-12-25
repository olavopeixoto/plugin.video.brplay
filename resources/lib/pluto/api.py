"""Anonymous access to Pluto TV: the same public API its site uses, without any account."""

import re
import uuid

from resources.lib.core import cache, config, http_client, kodi
from resources.lib.pluto import countries

SITE = 'https://pluto.tv'
BOOT_URL = 'https://boot.pluto.tv/v4/start'
SESSION_KEY = cache.make_key('pluto_session', 1)
# The session lasts 24 hours and Pluto asks for a new one every 8
SESSION_SECONDS = 6 * 3600
ID_RE = re.compile(r'[0-9a-f]{24}')


def _headers(token=''):
    headers = {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Accept': 'application/json',
        'Referer': f'{SITE}/',
        'Origin': SITE,
    }
    if token:
        headers['Authorization'] = f'Bearer {token}'
    return headers


# How the TV app introduces itself. To the site, Pluto TV sends advertisements without sound in many channels, and
# the player takes the missing sound for the end of the transmission.
TV_APP = {
    'appName': 'androidtv',
    'appVersion': '5.40.0',
    'deviceVersion': '9',
    'deviceModel': 'AFTMM',
    'deviceMake': 'amazon',
    'deviceType': 'android,tv',
}


def _new_session(app=None, country=''):
    params = {
        'appName': 'web',
        'appVersion': '9.1.0',
        'deviceVersion': '131.0.0',
        'deviceModel': 'web',
        'deviceMake': 'chrome',
        'deviceType': 'web',
        'clientID': str(uuid.uuid4()),
        'clientModelNumber': '1.0.0',
        'serverSideAds': 'false',
        **(app or {}),
    }
    resp = http_client.request('GET', BOOT_URL, params=params, headers={**_headers(), **countries.headers(country)}, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    if country and ((data.get('session') or {}).get('countryCode') or '').lower() != country:
        raise ValueError(f'Pluto TV did not open the session of {country}')
    return {
        'servers': data['servers'],
        'token': data['sessionToken'],
        'stitcher_params': data.get('stitcherParams') or '',
    }


def _session_key(country):
    return cache.make_key('pluto_session', 1, country) if country else SESSION_KEY


def get_session(country=''):
    """Session shared by the lists and the schedule; playback never uses it."""
    session = cache.get(_session_key(country), SESSION_SECONDS)
    if not session:
        session = _new_session(country=country)
        cache.set_value(_session_key(country), session)
    return session


def get(server, path, country='', **params):
    """Return the JSON of one address on one of Pluto's servers ('channels', 'vod' or 'search')."""
    resp = None
    for _ in range(2):
        session = get_session(country)
        resp = http_client.request(
            'GET', session['servers'][server] + path, params=params, headers=_headers(session['token']), timeout=15
        )
        if resp.status_code not in (401, 403):
            break
        kodi.log(f'Pluto TV: session refused (HTTP {resp.status_code}); opening another')
        cache.delete_key(_session_key(country))
    resp.raise_for_status()
    return resp.json()


def is_id(value):
    return bool(ID_RE.fullmatch(value or ''))


def join_id(country, item_id):
    """Channels of other countries carry the country in the id, as in us:0123..."""
    return f'{country}:{item_id}' if country else item_id


def split_id(value):
    """Return (country, id); the country is empty for the user's own."""
    country, separator, item_id = (value or '').partition(':')
    return (country, item_id) if separator and country in countries.COUNTRIES else ('', value or '')


def stream_url(kind, item_id, country=''):
    """Return a playable address; kind is 'channel' or 'episode' (also used for movies).

    Pluto allows one stream per session, so each playback opens its own: two devices, or a quick
    channel change, would otherwise stop each other.
    """
    session = _new_session(TV_APP if kind == 'channel' else None, country)
    return (
        f"{session['servers']['stitcher']}/v2/stitch/hls/{kind}/{item_id}/master.m3u8"
        f"?{session['stitcher_params']}&jwt={session['token']}&masterJWTPassthrough=true"
    )
