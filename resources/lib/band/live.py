
from concurrent.futures import ThreadPoolExecutor

from resources.lib import stations as station_choices
from resources.lib.band import site
from resources.lib.core import kodi, streams

BAND_REFERER = 'https://bandplay.com/'
BAND_ORIGIN = 'https://bandplay.com'
# The Bandplay sign-in page lives on login.band.com.br
BAND_COOKIE_DOMAINS = ('bandplay.com', 'band.com.br')

DEFAULT_BAND_LIVE_URL = (
    'https://hqf6tcxuhk.singularcdn.net.br/live/'
    '019a797e-eeb8-7eda-9518-132403ccb160/playlist.m3u8'
    '?sjwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.'
    'eyJ1cmlfc3ViIjoiLzAxOWE3OTdlLWVlYjgtN2VkYS05NTE4LTEzMjQwM2NjYjE2MC8iLCJ1aWQiOiIwMWEyOWIyZi04OGVlLTdiZGMtYjQ3MS02MTliYjNlMzJiZTkiLCJyYXUiOm51bGwsImJleSI6ZmFsc2UsImlpcCI6ZmFsc2UsIm5iZiI6MTc5Nzg5OTkxMywiaWF0IjoxNzk3ODk5OTEzLCJleHAiOjE4Mjk0MzU5MTMsImp0aSI6IjAxYTI5YjJmLTg4ZWUtN2JkYy1iNDcxLTYxOWJiM2UzMmJlOSIsImlzcyI6IlNwYWxsYSJ9.'
    '041qDFzulvHP6YMgMkj64ayoppRiTzStNB3hSKwCu4c'
)
MAIN_CHANNEL_ID = 'band_live'
# (channel id, page under /ao-vivo, player id, schedule region id, name)
# Capitals first: the order is the one of the old band_region setting.
BAND_STATIONS = [
    ('band_live', 'band-nacional', '019a797e-eeb8-7eda-9518-132403ccb160', '6790065de29d84a86b893aa8', 'São Paulo (SP)'),
    ('band_rio', 'band-rio-de-janeiro', '0194f211-4229-749f-a47e-58f819471024', '67900440e29d84a86b893a8c', 'Rio de Janeiro (RJ)'),
    ('band_minas', 'band-minas-gerais', '0195cdf3-d8d8-74b6-9516-6c79c06bcec8', '679004fee29d84a86b893a96', 'Minas Gerais (MG)'),
    ('band_brasilia', 'band-brasilia', '0195ed65-6002-7fe1-9037-745645406075', '679005a4e29d84a86b893aa0', 'Brasília (DF)'),
    ('band_bahia', 'band-bahia', '0196ff1e-8bbc-76d9-bcda-cfe58c2b0be6', '679005c1e29d84a86b893aa2', 'Bahia (BA)'),
    ('band_parana', '133845', '01a14021-4cb8-76e0-a5be-440b060c5973', '67900352e29d84a86b893a7e', 'Paraná (PR)'),
    ('band_rs', 'band-rio-grande-do-sul', '01995331-340e-7730-9dc8-ddcbf32b45a1', '6790046de29d84a86b893a8e', 'Rio Grande do Sul (RS)'),
    ('band_rn', 'band-rio-grande-do-norte', '0197a39b-ee99-7b8a-9364-54800d7ed371', '679004a2e29d84a86b893a91', 'Rio Grande do Norte (RN)'),
    ('band_campinas', 'band-campinas', '0197a7cd-ca64-7087-a66b-1d4482670af5', '6790030ce29d84a86b893a7c', 'Campinas (SP)'),
    ('band_vale', 'band-vale', '019f1f7e-301f-71d7-b7a9-98a9d3c8c33f', '6734ed3d65652641b01d3938', 'Vale do Paraíba (SP)'),
    ('band_paulista', 'band-paulista', '019cc41a-ccc4-75e0-a31f-9bf47fad8d8b', '679002abe29d84a86b893a7a', 'Interior Paulista (SP)'),
    # Its own programs are on YouTube; the page and the player are the ones of the network, for the other hours
    ('band_piaui', 'band-nacional', '019a797e-eeb8-7eda-9518-132403ccb160', '679004e0e29d84a86b893a94', 'Piauí (PI)'),
]
BAND_PIAUI_ID = 'band_piaui'
BAND_PIAUI_YT_CHANNEL_ID = 'UCiC-HiqvgbVZIRPfrRkiH_g'
BAND_INTERIOR_IDS = ('band_campinas', 'band_vale', 'band_paulista')


def _visible_stations():
    choice = station_choices.load(station_choices.BAND)
    return [
        station
        for station in BAND_STATIONS
        if station_choices.is_chosen(
            choice,
            station_choices.INTERIOR if station[0] in BAND_INTERIOR_IDS else station_choices.CAPITALS,
            station[0],
        )
    ]


def get_live_channels():
    has_custom = bool(kodi.setting('band_custom_m3u8', '').strip())

    stations = _visible_stations()
    with ThreadPoolExecutor(max_workers=6) as executor:
        schedules = list(executor.map(site.get_programs, [station[3] for station in stations]))

    items = []
    for (channel_id, _, _, _, region), programs in zip(stations, schedules):
        name = f'Band - {region}'
        is_custom = has_custom and channel_id == MAIN_CHANNEL_ID
        item = {
            'is_playable': True,
            'play_action': 'play_band',
            'live': True,
            'id': channel_id,
            'label': f'[B]{name}[/B]',
            'meta': {
                'title': name,
                'tvshowtitle': name,
                'plot': 'Sinal ao vivo da Band.' + (' (usando URL customizada)' if is_custom else ''),
                'studio': 'Band',
                'mediatype': 'episode',
            },
            'art': {
                'icon': kodi.channel_logo('band'),
                'thumb': kodi.channel_logo('band'),
                'clearlogo': kodi.channel_logo('band'),
                'fanart': kodi.fanart_default(),
            },
        }
        items.append(streams.apply_schedule(item, programs))

    return items


def play_channel(channel_id, title=''):
    station = next((entry for entry in BAND_STATIONS if entry[0] == channel_id), BAND_STATIONS[0])
    is_main = station[0] == MAIN_CHANNEL_ID
    name = title or f'Band - {station[4]}'
    custom_url = kodi.setting('band_custom_m3u8', '').strip() if is_main else ''
    if custom_url:
        cookie_header = kodi.setting('band_token', '').strip()
        streams.play_custom_hls(
            custom_url,
            name,
            'Band',
            cookie_header=streams.cookies_for_url(cookie_header, custom_url, BAND_COOKIE_DOMAINS),
            referer=BAND_REFERER,
            origin=BAND_ORIGIN,
        )
        return

    if channel_id == BAND_PIAUI_ID:
        video_id, live_title = streams.find_youtube_channel_live(BAND_PIAUI_YT_CHANNEL_ID)
        if video_id:
            streams.play_youtube_video(video_id, live_title or name, 'Band')
            return

    stream_url, error = site.resolve_stream('live', station[2], f'{site.SITE_URL}/ao-vivo/{station[1]}')
    if is_main and error:
        stream_url = DEFAULT_BAND_LIVE_URL
    if not stream_url:
        streams.notify_channel_down(name, error)
        return
    streams.play_custom_hls(stream_url, name, 'Band', referer=site.SITE_REFERER, origin=site.SITE_URL)
