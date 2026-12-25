
import time

from resources.lib.core import cache, config, http_client, kodi, noads, streams

SBT_REFERER = 'https://mais.sbt.com.br/'
SBT_ORIGIN = 'https://mais.sbt.com.br'
SBT_COOKIE_DOMAINS = ('sbt.com.br',)
SBT_DAI_TOKEN_URL = 'https://content-api-prod.maissbt.com.br/v1/dai/token'
SBT_EPG_URL = 'https://content-api-prod.maissbt.com.br/epg'
SBT_EPG_CACHE_SECONDS = 1800
SBT_EPG_HOURS = 48

# All +SBT channels: Google DAI event_id (auto-renewed on every play) or direct FAST HLS URL
SBT_CHANNELS = [
    {
        'id': 'sbt_live',
        'logo': 'sbt',
        'epg_id': '6353271246112',
        'name': 'SBT - Ao Vivo (+SBT)',
        'event_id': 'Gmgmn9icSMOL6TAePageWQ',
        'plot': 'Sinal nacional do SBT.',
    },
    {
        'id': 'sbt_news',
        'logo': 'sbt_news',
        'epg_id': '697347be-9993-4e73-9686-7bd1a1c3e0e2',
        'name': 'SBT News (+SBT)',
        'event_id': 'xeOYqkegRUyawPuCPaN2Rw',
        'plot': 'Canal de notícias do SBT.',
    },
    {
        'id': 'sbt_show_do_milhao',
        'logo': 'show_do_milhao',
        'epg_id': '6356335878112',
        'name': 'Show do Milhão (+SBT)',
        'event_id': 'mOT4aWNBS6aNcSgv2cSyBA',
        'plot': 'Canal 24 horas do Show do Milhão.',
    },
    {
        'id': 'sbt_kids',
        'logo': 'sbt_kids',
        'epg_id': '6341479532112',
        'name': 'SBT Kids (+SBT)',
        'direct_url': 'https://stream.maissbt.com/api/fast-channel/playlists/65/live-video.m3u8?level=3',
        'plot': 'Canal linear infantil 24h SBT Kids via +SBT (HLS direto).',
    },
    # Stations of the Cidade Verde group; they do not publish a schedule, so the guide is the one of the network
    {
        'id': 'sbt_pi',
        'logo': 'sbt',
        'logo_url': 'https://cidadeverde.com/assets/images/cvplay/tv-canal-51-min.png',
        'epg_id': '6353271246112',
        'name': 'SBT Piauí - TV Cidade Verde',
        'direct_url': 'https://6836041ea1117.streamlock.net/cverde/cverde/playlist.m3u8',
        'plot': 'Sinal ao vivo da TV Cidade Verde, afiliada do SBT em Teresina. A programação exibida é a da rede.',
    },
    {
        'id': 'sbt_picos',
        'logo': 'sbt',
        'logo_url': 'https://cidadeverde.com/assets/images/cvplay/tv-canal-picos-min.png',
        'epg_id': '6353271246112',
        'name': 'SBT Picos (PI) - TV Cidade Verde',
        'direct_url': 'https://stmv1.transmissaodigital.com/tvcidadeverde/tvcidadeverde/playlist.m3u8',
        'plot': 'Sinal ao vivo da TV Cidade Verde de Picos, afiliada do SBT. A programação exibida é a da rede.',
    },
]


def _api_headers():
    return {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Accept': 'application/json',
        'X-App-Type': 'web',
        'Referer': SBT_REFERER,
        'Origin': SBT_ORIGIN,
    }


def _get_schedules():
    """Return {epg id: [(start, end, title), ...]} for the coming hours, or {} when unavailable."""
    key = cache.make_key('sbt_live_schedules', 2)
    cached = cache.get(key, SBT_EPG_CACHE_SECONDS)
    if cached:
        return cached
    now_ms = time.time() * 1000
    schedules = {}
    try:
        resp = http_client.request('GET', SBT_EPG_URL, headers=_api_headers(), timeout=8)
        for channel in (resp.json() if resp.ok else None) or []:
            programs = []
            for program in channel.get('programs') or []:
                start, end = program.get('startTime') or 0, program.get('endTime') or 0
                if end < now_ms or start > now_ms + SBT_EPG_HOURS * 3600 * 1000:
                    continue
                title = (program.get('title') or '').strip()
                episode = (program.get('episodeName') or '').strip()
                if episode and episode != title:
                    title = f'{title}: {episode}' if title else episode
                programs.append((start // 1000, end // 1000, title))
            schedules[str(channel.get('id'))] = programs
    except Exception as exc:
        kodi.log(f'+SBT EPG failed: {exc}')
    if schedules:
        cache.set_value(key, schedules)
    return schedules


def _get_dai_token(event_id):
    """Return the short-lived public token the +SBT site sends to open this channel, if it needs one."""
    try:
        resp = http_client.request('GET', SBT_DAI_TOKEN_URL, headers=_api_headers(), timeout=8)
        token = (resp.json() or {}).get('token') if resp.ok else None
        if token and f'event={event_id}~' in token:
            return token
    except Exception as exc:
        kodi.log(f'+SBT DAI token failed: {exc}')
    return ''


def _resolve_dai_manifest(event_id):
    """Request a fresh Google DAI linear HLS master.m3u8 session URL."""
    session_url = f'https://dai.google.com/ssai/event/{event_id}/streams'
    headers = {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Referer': SBT_REFERER,
        'Origin': SBT_ORIGIN,
    }
    token = _get_dai_token(event_id)
    try:
        resp = http_client.request(
            'POST',
            session_url,
            headers=headers,
            data={'auth-token': token} if token else None,
            timeout=8,
        )
        if resp.ok:
            manifest = (resp.json() or {}).get('stream_manifest')
            if manifest:
                kodi.log(f'+SBT DAI session resolved for event {event_id}')
                return manifest
        kodi.log(f'+SBT DAI session HTTP {resp.status_code} for event {event_id}')
    except Exception as exc:
        kodi.log(f'+SBT DAI session failed for {event_id}: {exc}')
    return None


def _original_stream(channel_id):
    """With NoADS on, return the channel without the added advertisements, if that address is on air."""
    url = noads.sbt_original(channel_id)
    if not url:
        return ''
    headers = {'User-Agent': config.DEFAULT_USER_AGENT, 'Referer': SBT_REFERER, 'Origin': SBT_ORIGIN}
    error = streams.probe_stream(url, headers)
    if error:
        kodi.log(f'NoADS: original stream of {channel_id} unavailable ({error}); using the standard one')
        return ''
    return url


def get_live_channels():
    custom_url = kodi.setting('sbt_custom_m3u8', '').strip()

    schedules = _get_schedules()
    items = []
    for ch in SBT_CHANNELS:
        logo = ch.get('logo_url') or kodi.channel_logo(ch['logo'])
        item = {
            'is_playable': True,
            'play_action': 'play_sbt',
            'live': True,
            'id': ch['id'],
            'label': f"[B]{ch['name']}[/B]",
            'meta': {
                'title': ch['name'],
                'tvshowtitle': ch['name'],
                'plot': ch['plot'],
                'studio': 'SBT',
                'mediatype': 'episode',
            },
            'art': {
                'icon': logo,
                'thumb': logo,
                'clearlogo': logo,
                'fanart': kodi.fanart_default(),
            },
        }
        try:
            streams.apply_schedule(item, schedules.get(ch['epg_id']))
        except Exception as exc:
            # A broken guide must not hide the channel
            kodi.log(f"+SBT: schedule of {ch['id']} ignored: {exc}")
        items.append(item)

    if custom_url:
        items.append(
            {
                'is_playable': True,
                'play_action': 'play_sbt',
                'live': True,
                'id': 'sbt_custom',
                'label': '[B]+SBT - Endereço personalizado[/B]',
                'meta': {
                    'title': '+SBT - Endereço personalizado',
                    'tvshowtitle': '+SBT - Endereço personalizado',
                    'plot': 'Endereço HLS definido em Configurações > Avançado.',
                    'studio': 'SBT',
                    'mediatype': 'episode',
                },
                'art': {
                    'icon': kodi.icon_default(),
                    'thumb': kodi.icon_default(),
                    'fanart': kodi.fanart_default(),
                },
            }
        )

    return items


def play_channel(channel_id, title=''):
    cookie_header = kodi.setting('sbt_token', '').strip()

    if channel_id == 'sbt_custom':
        custom_url = kodi.setting('sbt_custom_m3u8', '').strip()
        streams.play_custom_hls(
            custom_url,
            title or '+SBT - Endereço personalizado',
            'SBT',
            cookie_header=streams.cookies_for_url(cookie_header, custom_url, SBT_COOKIE_DOMAINS),
            referer=SBT_REFERER,
            origin=SBT_ORIGIN,
        )
        return

    channel = next((c for c in SBT_CHANNELS if c['id'] == channel_id), None)
    if not channel:
        kodi.notify(kodi.lang(34101), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item(title or 'SBT'), succeeded=False)
        return

    if channel.get('direct_url'):
        stream_url = channel['direct_url']
    else:
        stream_url = _original_stream(channel_id) or _resolve_dai_manifest(channel['event_id'])
        if not stream_url:
            streams.notify_channel_down(title or channel['name'])
            return

    streams.play_custom_hls(
        stream_url,
        title or channel['name'],
        'SBT',
        cookie_header=streams.cookies_for_url(cookie_header, stream_url, SBT_COOKIE_DOMAINS),
        referer=SBT_REFERER,
        origin=SBT_ORIGIN,
    )
