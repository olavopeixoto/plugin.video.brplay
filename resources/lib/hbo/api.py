"""HBO Max: login, signed requests and the catalogue data. The catalogue also opens without a login."""

import base64
import hashlib
import hmac
import json
import time
import uuid
from urllib.parse import urlencode, urlsplit

from resources.lib.core import cache, choice_file, http_client, kodi

BASE_URL = 'https://default.any-any.prd.api.discomax.com'
CLIENT_ID = 'b6746ddc-7bc7-471f-a16c-f6aaf0c34d26'
FLAGS_PROJECT_ID = 'd8665e86-8706-415d-8d84-d55ceddccfb5'
APP_VERSION = '22.2.0.77'
USER_AGENT = f'androidtv beam/{APP_VERSION} (android/9; pt-BR; SHIELD Android TV-NVIDIA; Build/1)'
PAGE_SIZE = 50
SESSION_FILE = 'hbo_session.json'
GUEST_KEY = cache.make_key('hbo_guest', 1)
GUEST_SECONDS = 6 * 3600
SETUP_SECONDS = 30 * 60
# Related objects are nested; deeper than this they only repeat
MAX_DEPTH = 7


class HboError(Exception):
    """A refusal from HBO Max; code is the one it sent."""

    def __init__(self, code, detail=''):
        super().__init__(detail or code)
        self.code = code


class SignInNeeded(HboError):
    """The stored login is no longer accepted."""


# --- Stored login ------------------------------------------------------------------------------

def load_session():
    return choice_file.read(SESSION_FILE)


def update_session(**changes):
    choice_file.write(SESSION_FILE, {**load_session(), **changes})


def clear_session():
    choice_file.write(SESSION_FILE, {})


def is_signed_in():
    return bool(load_session().get('token'))


# --- Requests ----------------------------------------------------------------------------------

def _sign(key, method, address, body):
    now = int(time.time())
    message = f'{now}:{method}:{address}:{body}'.encode()
    digest = hmac.new(base64.b64decode(key['key']), message, hashlib.sha256).hexdigest()
    return f"{key['id']}:{now}:{digest.lstrip('0') or '0'}"


def _error(data):
    """Return (code, detail) of an error answer, or None."""
    if not isinstance(data, dict):
        return None
    if data.get('errors'):
        first = data['errors'][0]
        return first.get('code') or '', first.get('detail') or first.get('message') or ''
    if data.get('type') == 'Error':
        return '', data.get('message') or ''
    return None


class Client:
    """One device for HBO Max, either signed in or a guest."""

    def __init__(self, device_id, token=''):
        self.device_id = device_id
        self.token = token
        self.setup = None

    def _send(self, method, url, params=None, payload=None, key=None):
        if params:
            url = f'{url}?{urlencode(params)}'
        body = '' if payload is None else json.dumps(payload, separators=(',', ':'))
        headers = {
            'User-Agent': USER_AGENT,
            'Accept-Language': 'pt-BR',
            'x-disco-client': f'ANDROIDTV:9:beam:{APP_VERSION}',
            'x-disco-params': 'realm=bolt,bid=beam,features=ar',
            'x-device-info': (
                f'beam/{APP_VERSION} (NVIDIA/SHIELD Android TV; android/9-mdarcy-userdebug; {self.device_id}/{CLIENT_ID})'
            ),
        }
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'
        if body:
            headers['Content-Type'] = 'application/json'
        if key:
            parts = urlsplit(url)
            address = f'{parts.path}?{parts.query}' if parts.query else parts.path
            headers['x-disco-client-id'] = _sign(key, method, address, body)
        resp = http_client.request(method, url, data=body or None, headers=headers, timeout=20)
        if resp.status_code == 204 or not resp.content:
            if not resp.ok:
                raise HboError(f'HTTP {resp.status_code}')
            return None
        try:
            data = resp.json()
        except ValueError:
            raise HboError(f'HTTP {resp.status_code}') from None
        error = _error(data)
        if error:
            code, detail = error
            raise (SignInNeeded if code == 'invalid.token' else HboError)(code or f'HTTP {resp.status_code}', detail)
        if not resp.ok:
            raise HboError(f'HTTP {resp.status_code}')
        return data

    def open(self):
        """Get a guest token, when there is none, and the addresses and key every request needs."""
        if not self.token:
            data = self._send('GET', f'{BASE_URL}/token', params={'realm': 'bolt'})
            self.token = data['data']['attributes']['token']
        setup = self._send('POST', f'{BASE_URL}/session-context/headwaiter/v1/bootstrap', payload={})
        flags = self._send(
            'POST', f'{BASE_URL}/labs/api/v1/sessions/feature-flags/decisions', payload={'projectId': FLAGS_PROJECT_ID}
        )
        keys = (flags.get('hmacKeys') or {}).get('config') or {}
        key = keys.get('androidtv') or keys.get('android') or (flags.get('config-hmac') or {}).get('config')
        groups = setup['apiGroups']
        self.setup = {
            'key': {'id': key['id'], 'key': key['key']} if key else None,
            'paths': {
                entry['path']: groups[entry['apiGroup']]['baseUrl'].format(**setup['routing'])
                for entry in setup['endpoints']
            },
        }
        return self

    def request(self, method, path, params=None, payload=None):
        matches = [prefix for prefix in self.setup['paths'] if path.startswith(prefix)]
        if not matches:
            raise HboError('unknown endpoint', path)
        base = self.setup['paths'][max(matches, key=len)]
        return self._send(method, base + path, params=params, payload=payload, key=self.setup['key'])


def _setup_key(client):
    return cache.make_key('hbo_setup', 1, hashlib.sha256(client.token.encode('utf-8')).hexdigest())


def _client():
    """The client of the stored login or, without one, a guest that lasts a few hours."""
    session = load_session()
    if session.get('token'):
        client = Client(session['device_id'], session['token'])
    else:
        guest = cache.get(GUEST_KEY, GUEST_SECONDS)
        if not guest:
            client = Client(str(uuid.uuid4())).open()
            cache.set_value(GUEST_KEY, {'device_id': client.device_id, 'token': client.token})
            cache.set_value(_setup_key(client), client.setup)
            return client
        client = Client(guest['device_id'], guest['token'])
    client.setup = cache.get(_setup_key(client), SETUP_SECONDS)
    if not client.setup:
        client.open()
        cache.set_value(_setup_key(client), client.setup)
    return client


def request(method, path, params=None, payload=None):
    try:
        return _client().request(method, path, params, payload)
    except SignInNeeded:
        if is_signed_in():
            kodi.log('HBO Max: session refused')
            clear_session()
            raise
    # The guest expired: start another one
    cache.delete_key(GUEST_KEY)
    return _client().request(method, path, params, payload)


# --- Data --------------------------------------------------------------------------------------

def resolve(data):
    """Put each related object inside the one that mentions it."""
    linked = {(row['type'], row['id']): row for row in data.get('included') or []}

    def build(row, depth=0):
        row = linked.get((row['type'], row['id']), row)
        result = {'id': row['id'], 'type': row['type'], **(row.get('attributes') or {}), 'meta': row.get('meta') or {}}
        if depth < MAX_DEPTH:
            for name, relation in (row.get('relationships') or {}).items():
                related = relation.get('data')
                if isinstance(related, list):
                    result[name] = [build(entry, depth + 1) for entry in related]
                elif related:
                    result[name] = build(related, depth + 1)
        return result

    main = data['data']
    return [build(row) for row in main] if isinstance(main, list) else build(main)


def _content(path, page=None, **extra):
    params = {
        'include': 'default',
        'decorators': 'viewingHistory,isFavorite,contentAction,badges',
        'page[items.size]': PAGE_SIZE,
        **extra,
    }
    if page:
        params['page[items.number]'] = page
    return resolve(request('GET', path, params))


def collection(collection_id, page=1, **filters):
    return _content(f'/cms/collections/{collection_id}', page, **filters)


def route(address):
    """A page of the app, such as /home or /genre/horror."""
    return _content(f"/cms/routes/{address.lstrip('/')}").get('target') or {}


def show(show_id):
    page = _content(f'/cms/routes/show/{show_id}')
    pending = [page]
    while pending:
        node = pending.pop(0)
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            if (node.get('show') or {}).get('id') == show_id:
                return node['show']
            pending.extend(value for value in node.values() if isinstance(value, (dict, list)))
    return {}


def episodes(show_id, season, page=1):
    return collection(
        'generic-show-page-rail-episodes-tabbed-content', page, **{'pf[show.id]': show_id, 'pf[seasonNumber]': season}
    )


def search(query, page=1):
    key = cache.make_key('hbo_search_collection', 1)
    collection_id = cache.get(key, 24 * 3600)
    if not collection_id:
        found = resolve(request('GET', '/cms/routes/search/result', {'include': 'default'}))
        collection_id = found['target']['items'][0]['collection']['id']
        cache.set_value(key, collection_id)
    return collection(collection_id, page, **{'pf[query]': query})


def edit_id_of_show(show_id):
    """The version of a movie that is on the service now."""
    data = resolve(request('GET', f'/content/videos/{show_id}/activeVideoForShow', {'include': 'edit'}))
    return data['edit']['id']


def playback(edit_id, max_height, hdr, secure):
    """Ask for the manifest and license of a video, declaring what the device can decode."""
    def levels(low):
        return {
            'framerate': {'max': 60, 'min': 0},
            'height': {'max': max_height, 'min': low},
            'width': {'max': max_height * 16 // 9, 'min': low},
        }

    video = [{'codec': 'h264', 'levelConstraints': levels(48), 'maxLevel': '5.2', 'profiles': ['baseline', 'main', 'high']}]
    if max_height > 1080 or hdr:
        video.append({'codec': 'h265', 'levelConstraints': levels(144), 'maxLevel': '5.1', 'profiles': ['main', 'main10']})
    return request(
        'POST',
        '/playback-orchestrator/any/playback-orchestrator/v1/playbackInfo',
        payload={
            'appBundle': 'com.wbd.stream',
            'applicationSessionId': str(uuid.uuid4()),
            'capabilities': {
                'codecs': {
                    'audio': {
                        'decoders': [
                            {'codec': 'aac', 'profiles': ['lc', 'he', 'hev2', 'xhe']},
                            {'codec': 'eac3', 'profiles': ['atmos']},
                        ]
                    },
                    'video': {'decoders': video, 'hdrFormats': ['hdr10', 'dolbyvision', 'hlg'] if hdr else []},
                },
                'contentProtection': {
                    'contentDecryptionModules': [
                        {'drmKeySystem': 'widevine', 'maxSecurityLevel': 'L1' if secure else 'L3'}
                    ]
                },
                'manifests': {'formats': {'dash': {}}},
            },
            'consumptionType': 'streaming',
            'deviceInfo': {
                'player': {
                    'mediaEngine': {'name': '', 'version': ''},
                    'playerView': {'height': max_height, 'width': max_height * 16 // 9},
                    'sdk': {'name': '', 'version': ''},
                }
            },
            'editId': edit_id,
            'firstPlay': False,
            'gdpr': False,
            'playbackSessionId': str(uuid.uuid4()),
            'userPreferences': {},
        },
    )
