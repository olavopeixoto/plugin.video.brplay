
from urllib.parse import unquote, urlsplit

from resources.lib import stations as station_choices
from resources.lib.core import cache, config, http_client, kodi, noads, streams

RECORD_REFERER = 'https://www.recordplus.com/'
RECORD_ORIGIN = 'https://www.recordplus.com'
RECORD_COOKIE_DOMAINS = ('recordplus.com',)

# Public channel list used by the website; the signed links last a few hours.
RECORD_EPG_URL = 'https://api-epg.recordplus.com/v1/epg/channels'
RECORD_GUIDE_URL = 'https://api-epg.recordplus.com/v1/epg/miniguide'
RECORD_DAI_URL = 'https://dai.google.com/ssai/event/{asset_key}/streams'
RECORD_EPG_PREFIX = 'recordplus:'
RECORD_EPG_CACHE_SECONDS = 1800
RECORD_GUIDE_CACHE_SECONDS = 600
RECORD_SP_EPG_ID = 'sp'
RECORD_NEWS_EPG_ID = 'ottpri_rnw_1708'
RECORD_NEWS_ID = 'record_news'

DEFAULT_RECORD_SP_URL = (
    'https://spo4.akamaized.net/hls/live/2029736/spo4/index.m3u8'
    '?hdnts=exp=1797915000~acl=/hls/live/2029736/spo4/*'
    '~hmac=d1cac500f72dda1cac4ca5a81861addab7268c982e5153471da7511d66da5173'
)

RECORD_CHANNELS = [
    {
        'id': 'record_news',
        'logo': 'record_news',
        'name': 'Record News - Ao Vivo',
        'plot': 'Canal de notícias 24 horas da Record.',
        'urls': [
            'https://rnw-rn.otteravision.com/rnw/rn/rnw_rn.m3u8',
            'https://stream.ads.ottera.tv/playlist.m3u8?network_id=2116',
            'https://cdn-5.nxplay.com.br/RECORD_NEWS/index.m3u8',
        ],
    },
    {
        'id': 'record_tropical',
        'logo': 'tv_tropical',
        'name': 'TV Tropical - Record (RN)',
        'plot': 'Sinal ao vivo da TV Tropical, afiliada da Record no Rio Grande do Norte.',
        'urls': [
            'https://video08.logicahost.com.br/portaldatropical02/portaldatropical02/playlist.m3u8',
        ],
    },
    {
        'id': 'record_antena_10',
        'logo': 'record',
        'name': 'TV Antena 10 - Record (PI)',
        'plot': 'Sinal ao vivo da TV Antena 10, afiliada da Record no Piauí.',
        'urls': [
            'https://srt01.logicahost.com.br/a10mais/index.m3u8',
        ],
    },
    {
        'id': 'record_sictv',
        'logo': 'sic_tv',
        'name': 'SIC TV - Record (RO)',
        'plot': 'Sinal ao vivo da SIC TV, afiliada da Record em Rondônia.',
        'urls': [
            'https://parecisfmlive.brasilstream.com.br/hls/parecisfmlive/index.m3u8',
        ],
    },
]


# Region slug (or fixed channel id) and name, in the order of the old record_capital setting.
RECORD_CAPITALS = [
    ('sao-paulo', 'São Paulo (SP)'),
    ('rio', 'Rio de Janeiro (RJ)'),
    ('minas', 'Belo Horizonte (MG)'),
    ('brasilia', 'Brasília (DF)'),
    ('bahia', 'Salvador (BA)'),
    ('goias', 'Goiânia (GO)'),
    ('belem', 'Belém (PA)'),
    ('manaus', 'Manaus (AM)'),
    ('tv-guararapes', 'Recife (PE) - TV Guararapes'),
    ('tv-cidade', 'Fortaleza (CE) - TV Cidade'),
    ('record_tropical', 'Natal (RN) - TV Tropical'),
    ('ndtv', 'Florianópolis (SC) - ND+'),
    ('tv-vitoria', 'Vitória (ES) - TV Vitória'),
    ('ric', 'Curitiba (PR) - RIC'),
    ('guaiba', 'Porto Alegre (RS) - Guaíba'),
    ('record_sictv', 'Porto Velho (RO) - SIC TV'),
    ('record_antena_10', 'Teresina (PI) - TV Antena 10'),
]
# Same as above, for the old record_interior setting.
RECORD_INTERIOR = [
    ('th+', 'Campinas (SP) - TH+'),
    ('interior-sp', 'Ribeirão Preto (SP)'),
    ('litoral-e-vale', 'Santos e Vale (SP)'),
    ('paulista', 'Bauru (SP)'),
    ('rio-preto', 'São José do Rio Preto (SP)'),
    ('interior-rj', 'Campos dos Goytacazes (RJ)'),
    ('bahia-itabuna', 'Itabuna (BA)'),
]


def _request_headers():
    return {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Referer': RECORD_REFERER,
        'Origin': RECORD_ORIGIN,
    }


def _fetch_epg_channels(use_cache=True):
    """Return the RecordPlus live channels, or an empty list when the service is unavailable."""
    key = cache.make_key('record_epg_channels', 1)
    if use_cache:
        cached = cache.get(key, RECORD_EPG_CACHE_SECONDS)
        if cached:
            return cached

    channels = []
    try:
        for page in range(1, 6):
            resp = http_client.request(
                'GET',
                RECORD_EPG_URL,
                params={'pageNumber': page, 'pageSize': 500},
                headers=_request_headers(),
                timeout=10,
            )
            if not resp.ok:
                kodi.log(f'RecordPlus channels HTTP {resp.status_code}')
                break
            data = resp.json() or {}
            entries = data.get('entries') or []
            channels.extend(entry for entry in entries if entry.get('id') and entry.get('contents'))
            page_size = data.get('pageSize') or len(entries)
            if not entries or page * page_size >= (data.get('totalCount') or 0):
                break
    except Exception as exc:
        kodi.log(f'RecordPlus channels failed: {exc}')

    if channels:
        cache.set_value(key, channels)
    return channels


def _fetch_schedules(channels):
    """Return {channel id: [(start, end, title), ...]}, or {} when the guide is unavailable."""
    ids = {channel.get('channelId'): channel['id'] for channel in channels if channel.get('channelId')}
    if not ids:
        return {}
    key = cache.make_key('record_schedules', 1)
    cached = cache.get(key, RECORD_GUIDE_CACHE_SECONDS)
    if cached:
        return cached
    schedules = {}
    try:
        resp = http_client.request(
            'GET',
            RECORD_GUIDE_URL,
            params={'channelIds': ','.join(ids)},
            headers=_request_headers(),
            timeout=8,
        )
        for entry in (resp.json() if resp.ok else None) or []:
            schedules[ids.get(entry.get('channelId'), '')] = [
                (program.get('startTime') or 0, program.get('endTime') or 0, (program.get('title') or '').strip())
                for program in entry.get('programmes') or []
            ]
    except Exception as exc:
        kodi.log(f'RecordPlus guide failed: {exc}')
    if schedules:
        cache.set_value(key, schedules)
    return schedules


def _open_content(channel):
    """Return the DRM-free HLS content of a channel, if there is one."""
    for content in channel.get('contents') or []:
        if content.get('url') and not content.get('drm') and 'mpegurl' in (content.get('format') or '').lower():
            return content
    return None


def _widevine_license_url(content):
    """Return the Widevine license server RecordPlus lists for a DASH content, or an empty string."""
    if 'dash' not in (content.get('format') or '').lower():
        return ''
    drm = content.get('drm')
    widevine = drm.get('widevine') if isinstance(drm, dict) else None
    return ((widevine or {}).get('licenseUrl') or '').strip()


def _playable_content(channel):
    """Prefer the DRM-free HLS content; otherwise use the Widevine DASH one, if there is one."""
    content = _open_content(channel)
    if content:
        return content
    contents = channel.get('contents') or []
    return next((entry for entry in contents if entry.get('url') and _widevine_license_url(entry)), None)


def _query_key(part):
    return unquote(part.split('=', 1)[0])


def _compose_ssai_url(dai_url, channel_url, delivery):
    """Join the ad session and the signed channel URL the same way the RecordPlus player does."""
    delivery = delivery or {}
    if delivery.get('mode') != 'originPathProxy':
        return dai_url

    origin_param = delivery.get('originPathParameter') or 'originpath'
    dai = urlsplit(dai_url)
    channel = urlsplit(channel_url)
    dai_parts = [part for part in dai.query.split('&') if part]
    channel_parts = [part for part in channel.query.split('&') if part]
    dai_keys = {_query_key(part) for part in dai_parts}

    if (dai.scheme, dai.netloc, dai.path) == (channel.scheme, channel.netloc, channel.path) and origin_param in dai_keys:
        parts = dai_parts + [part for part in channel_parts if _query_key(part) not in dai_keys]
    else:
        parts = [part for part in channel_parts if _query_key(part) != origin_param]
        parts.append(f'{origin_param}={dai.path}')
    return f'{channel.scheme}://{channel.netloc}{channel.path}?{"&".join(parts)}'


def _resolve_epg_stream(epg_id):
    """Return (channel, stream_url, license_url); stream_url is None when the channel could not be opened."""
    # Not cached: the signature of the link expires within hours
    channels = _fetch_epg_channels(use_cache=False)
    channel = next((entry for entry in channels if entry.get('id') == epg_id), None)
    content = _playable_content(channel) if channel else None
    if not content:
        return channel, None, ''
    license_url = _widevine_license_url(content)

    ssai = content.get('ssai') or {}
    asset_key = ssai.get('assetKey')
    if not asset_key:
        return channel, content['url'], license_url

    if noads.uses_record_original(ssai):
        probe = streams.probe_dash if license_url else streams.probe_stream
        headers = {'User-Agent': config.DEFAULT_USER_AGENT, 'Referer': RECORD_REFERER, 'Origin': RECORD_ORIGIN}
        error = probe(content['url'], headers)
        if not error:
            return channel, content['url'], license_url
        kodi.log(f'NoADS: original stream of {epg_id} unavailable ({error}); using the standard one')

    try:
        resp = http_client.request(
            'POST',
            RECORD_DAI_URL.format(asset_key=asset_key),
            headers=_request_headers(),
            timeout=10,
        )
        manifest = (resp.json() or {}).get('stream_manifest') if resp.ok else None
        if manifest:
            return channel, _compose_ssai_url(manifest, content['url'], ssai.get('delivery')), license_url
        kodi.log(f'RecordPlus stream session HTTP {resp.status_code} for {epg_id}')
    except Exception as exc:
        kodi.log(f'RecordPlus stream session failed for {epg_id}: {exc}')
    return channel, None, license_url


def _regional_station(channel):
    """Return (group, position, key, display name), or None for national and thematic channels."""
    keys = [channel.get('id'), *(channel.get('regions') or [])]
    for group, prefix, stations in (
        (station_choices.CAPITALS, 'Record Capital', RECORD_CAPITALS),
        (station_choices.INTERIOR, 'Record Interior', RECORD_INTERIOR),
    ):
        for position, (key, name) in enumerate(stations):
            if key in keys:
                return group, position, key, f'{prefix} - {name}'
    if channel.get('regions'):
        # Station added by RecordPlus after this version: listed only when every interior station is shown.
        name = f"Record Interior - {(channel.get('title') or '').strip()}"
        return station_choices.INTERIOR, len(RECORD_INTERIOR), None, name
    return None


def _is_news(channel):
    return channel.get('id') in (RECORD_NEWS_ID, RECORD_NEWS_EPG_ID)


def _is_selected(channel, choice):
    station = _regional_station(channel)
    if station:
        return station_choices.is_chosen(choice, station[0], station[2])
    if _is_news(channel):
        return station_choices.is_chosen(choice, station_choices.OTHERS, RECORD_NEWS_ID)
    return station_choices.is_chosen(choice, station_choices.OTHERS, channel.get('id'))


def get_other_channels():
    """Return [(key, name)] of the channels that are not stations of a region, Record News first."""
    others = [
        (channel['id'], _epg_channel_name(channel))
        for channel in _fetch_epg_channels()
        if not _is_news(channel) and not _regional_station(channel)
    ]
    return [(RECORD_NEWS_ID, 'Record News')] + others if others else []


def _group_order(channel):
    """Capitals first, then interior stations, then the remaining channels."""
    station = _regional_station(channel)
    if not station:
        return 2, 0
    return (0 if station[0] == station_choices.CAPITALS else 1), station[1]


def _epg_channel_name(channel):
    station = _regional_station(channel)
    if station:
        return station[3]
    return (channel.get('title') or '').strip() or 'RecordPlus'


def _channel_logo(channel):
    """RecordPlus only has city pictures for the stations, so they use the bundled Record logo."""
    if channel['id'] == RECORD_NEWS_EPG_ID:
        return kodi.channel_logo('record_news')
    return kodi.channel_logo('record') if _regional_station(channel) else ''


def _build_epg_items(channels, schedules):
    items = []
    for channel in channels:
        if channel['id'] == RECORD_SP_EPG_ID:
            continue
        name = _epg_channel_name(channel)
        images = {image.get('type'): image.get('url') for image in channel.get('images') or []}
        thumb = images.get('landscape') or images.get('backdrop') or kodi.icon_default()
        plot = (channel.get('longDescription') or channel.get('description') or kodi.lang(35433)).strip()
        label = f'[B]{name}[/B]'
        item = {
            'is_playable': True,
            'play_action': 'play_record',
            'live': True,
            'id': f"{RECORD_EPG_PREFIX}{channel['id']}",
            'label': label,
            'meta': {
                'title': label,
                'tvshowtitle': name,
                'plot': plot,
                'studio': 'Record',
                'mediatype': 'episode',
            },
            'art': {
                'icon': thumb,
                'thumb': thumb,
                'clearlogo': _channel_logo(channel) or thumb,
                'fanart': images.get('backdrop') or kodi.fanart_default(),
            },
        }
        items.append(streams.apply_schedule(item, schedules.get(channel['id'])))
    return items


def get_live_channels():
    choice = station_choices.load(station_choices.RECORD)
    epg_channels = _fetch_epg_channels()
    schedules = _fetch_schedules(epg_channels)
    epg_ids = {channel['id'] for channel in epg_channels}
    fixed_channels = [
        {**channel, 'name': _regional_station(channel)[3]} if _regional_station(channel) else channel
        for channel in RECORD_CHANNELS
        if _is_selected(channel, choice) and not (channel['id'] == RECORD_NEWS_ID and RECORD_NEWS_EPG_ID in epg_ids)
    ]
    visible_channels = sorted((channel for channel in epg_channels if _is_selected(channel, choice)), key=_group_order)
    main_name = f'Record Capital - {dict(RECORD_CAPITALS)["sao-paulo"]} / Rede'
    has_custom = bool(kodi.setting('record_custom_m3u8', '').strip())

    items = [
        {
            'is_playable': True,
            'play_action': 'play_record',
            'live': True,
            'id': 'record_sp',
            'label': f'[B]{main_name}[/B]',
            'meta': {
                'title': main_name,
                'tvshowtitle': main_name,
                'plot': (
                    'Sinal ao vivo da Record São Paulo.'
                    + (' (usando URL customizada)' if has_custom else '')
                ),
                'studio': 'Record',
                'mediatype': 'episode',
            },
            'art': {
                'icon': kodi.channel_logo('record'),
                'thumb': kodi.channel_logo('record'),
                'clearlogo': kodi.channel_logo('record'),
                'fanart': kodi.fanart_default(),
            },
        }
    ]
    streams.apply_schedule(items[0], schedules.get(RECORD_SP_EPG_ID))
    if not _is_selected({'id': RECORD_SP_EPG_ID, 'regions': ['sao-paulo']}, choice):
        items.clear()
    items.extend(_build_epg_items(visible_channels, schedules))
    items.extend(streams.build_channel_items(fixed_channels, 'play_record', 'Record'))
    return items


def _play_stream(stream_url, title):
    cookie_header = kodi.setting('record_token', '').strip()
    streams.play_custom_hls(
        stream_url,
        title,
        'Record',
        cookie_header=streams.cookies_for_url(cookie_header, stream_url, RECORD_COOKIE_DOMAINS),
        referer=RECORD_REFERER,
        origin=RECORD_ORIGIN,
    )


def _play_epg_channel(epg_id, title):
    channel, stream_url, license_url = _resolve_epg_stream(epg_id)
    name = title or (_epg_channel_name(channel) if channel else 'RecordPlus')
    if stream_url and license_url:
        streams.play_widevine_dash(stream_url, license_url, name, 'Record', RECORD_REFERER, RECORD_ORIGIN)
        return
    if stream_url:
        _play_stream(stream_url, name)
        return

    if epg_id == RECORD_NEWS_EPG_ID:
        streams.play_hls_channel(RECORD_CHANNELS, 'record_news', 'Record', title=title)
        return

    if channel and not _playable_content(channel):
        kodi.resolve_url(kodi.create_list_item(name), succeeded=False)
        kodi.ok_dialog('RecordPlus', kodi.lang(35327, name))
    else:
        streams.notify_channel_down(name)


def play_channel(channel_id, title=''):
    if channel_id == 'record_sp':
        stream_url = kodi.setting('record_custom_m3u8', '').strip()
        name = title or 'Record TV SP / Rede'
        if not stream_url:
            _, stream_url, license_url = _resolve_epg_stream(RECORD_SP_EPG_ID)
            if stream_url and license_url:
                streams.play_widevine_dash(stream_url, license_url, name, 'Record', RECORD_REFERER, RECORD_ORIGIN)
                return
        _play_stream(stream_url or DEFAULT_RECORD_SP_URL, name)
        return

    if channel_id.startswith(RECORD_EPG_PREFIX):
        _play_epg_channel(channel_id[len(RECORD_EPG_PREFIX):], title)
        return

    streams.play_hls_channel(RECORD_CHANNELS, channel_id, 'Record', title=title)
