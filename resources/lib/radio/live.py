"""Brazilian radios, from resources/radios.json. Their list is separate because it is long."""

import json
import os
from urllib.parse import urljoin, urlsplit

from resources.lib.core import config, http_client, kodi, streams
from resources.lib.core.text import sort_key

RADIOS_FILE = os.path.join('resources', 'radios.json')
DEFAULT_MIME_TYPE = 'audio/mpeg'
HLS_MIME_TYPE = 'application/vnd.apple.mpegurl'


def _load():
    with open(os.path.join(kodi.ADDON_PATH, RADIOS_FILE), encoding='utf-8') as file:
        return json.load(file)


def get_live_channels():
    items = []
    for radio in sorted(_load(), key=lambda entry: sort_key(entry['name'])):
        logo = radio['logo'] or kodi.icon_default()
        items.append(
            {
                'is_playable': True,
                'play_action': 'play_radio',
                'live': True,
                'id': radio['id'],
                'number': radio['number'],
                'is_radio': True,
                'label': f"[B]{radio['name']}[/B]",
                'meta': {
                    'title': radio['name'],
                    'tvshowtitle': radio['name'],
                    'studio': radio['name'],
                    'mediatype': 'episode',
                },
                'art': {'icon': logo, 'thumb': logo, 'clearlogo': logo, 'fanart': kodi.fanart_default()},
            }
        )
    return items


def _inner_playlist(url):
    """Return the sound of an HLS list. Some lists announce MP3 as AAC, and only the inner one plays."""
    resp = http_client.request('GET', url, headers={'User-Agent': config.DEFAULT_USER_AGENT}, timeout=8)
    if not resp.ok:
        return ''
    lines = [line.strip() for line in resp.text.splitlines() if line.strip()]
    if not lines or not lines[0].startswith('#EXTM3U'):
        return ''
    address = next((line for line in lines if not line.startswith('#')), '')
    return urljoin(resp.url, address) if '#EXT-X-STREAM-INF' in resp.text else url


def _open_sound(url):
    """Return (address, MIME type) of a radio on air, or ('', '')."""
    try:
        if urlsplit(url).path.endswith('.m3u8'):
            return _inner_playlist(url), HLS_MIME_TYPE
        # The sound never ends, so only the answer is read
        resp = http_client.request(
            'GET', url, headers={'User-Agent': config.DEFAULT_USER_AGENT}, timeout=8, stream=True, retry=False
        )
        mime_type = resp.headers.get('Content-Type', '').split(';')[0].strip()
        resp.close()
        if resp.ok and not mime_type.startswith('text/'):
            return url, mime_type or DEFAULT_MIME_TYPE
    except Exception as exc:
        kodi.log(f'Radio: {urlsplit(url).hostname} unavailable: {type(exc).__name__}')
    return '', ''


def play_channel(channel_id, title=''):
    radio = next((entry for entry in _load() if entry['id'] == channel_id), None)
    if not radio:
        kodi.notify(kodi.lang(34101), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item(title or channel_id), succeeded=False)
        return
    if radio.get('video'):
        streams.play_hls_channel([radio], channel_id, radio['name'], title=title)
        return

    name = title or radio['name']
    address, mime_type = next(filter(lambda found: found[0], map(_open_sound, radio['urls'])), ('', ''))
    if not address:
        streams.notify_channel_down(name)
        return
    logo = radio['logo'] or kodi.icon_default()
    art = {'icon': logo, 'thumb': logo, 'fanart': kodi.fanart_default()}
    if mime_type == HLS_MIME_TYPE:
        # Kodi's music player does not open HLS; the video one does, also without a picture
        item = kodi.create_list_item(label=name, meta={'title': name, 'studio': name}, art=art, is_playable=True)
        item.setContentLookup(False)
        item.setMimeType(mime_type)
    else:
        item = kodi.create_audio_item(name, art, mime_type)
    item.setPath(address)
    kodi.log(f'Radio: playing {channel_id} from {urlsplit(address).hostname}')
    kodi.resolve_url(item, succeeded=True)
