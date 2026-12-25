"""Free channels of public, religious and independent broadcasters, from their own sites or YouTube channels."""

import json
import re
from concurrent.futures import ThreadPoolExecutor

from resources.lib.core import kodi, schedule, streams

STUDIO = 'TV aberta'
MEIO_NORTE_SITE = 'https://www.meionews.com'
DIA_TV_YOUTUBE_ID = 'UCKnMcgDLxDeq9HqUgLhtYbQ'
# DiaTV only tells when its main programs begin
DIA_TV_MAX_MINUTES = 120
SMALL_WORDS = ('a', 'o', 'e', 'de', 'do', 'da', 'dos', 'das', 'em', 'no', 'na', 'com')

# A channel with both plays the addresses first and YouTube when they fail
CHANNELS = [
    {
        'id': 'tv_brasil',
        'logo': 'tv_brasil',
        'name': 'TV Brasil',
        'plot': 'Sinal ao vivo da TV Brasil, a televisão pública nacional.',
        'urls': ['https://tvbrasil-stream.ebc.com.br/index.m3u8'],
    },
    {
        'id': 'tv_brasil_internacional',
        'logo': 'tv_brasil_internacional',
        'name': 'TV Brasil Internacional',
        'plot': 'Canal da TV Brasil para o exterior.',
        'urls': ['https://tvbrasilinternacional-stream.ebc.com.br/index.m3u8'],
        'youtube_id': 'UCDqQY7P_5eVPR1JctquwpPQ',
    },
    {
        'id': 'tve_rs',
        'logo': 'tve_rs',
        'name': 'TVE RS',
        'plot': 'Sinal ao vivo da TVE, a televisão pública do Rio Grande do Sul.',
        'urls': ['https://streaming.procergs.com.br:8443/tve/stve/playlist.m3u8'],
    },
    {
        'id': 'tv_camara',
        'logo': 'tv_camara',
        'name': 'TV Câmara',
        'plot': 'Sinal ao vivo da TV Câmara, da Câmara dos Deputados.',
        'urls': ['https://stream3.camara.gov.br/tv1/manifest.m3u8'],
    },
    {
        'id': 'tv_meio_norte',
        'logo_url': f'{MEIO_NORTE_SITE}/assets/tvs/tvmn.png',
        'name': 'TV Meio Norte (PI)',
        'plot': 'Sinal ao vivo da TV Meio Norte, de Teresina.',
        'urls': [
            'https://isaocorp.cloudecast.com/redemeio/index.m3u8',
            'https://maystreaming.cloudecast.com/redemeio/index.m3u8',
        ],
    },
    {
        'id': 'dia_tv',
        'logo': 'dia_tv',
        'name': 'DiaTV',
        'plot': 'Canal de criadores de conteúdo, transmitido pelo YouTube.',
        'youtube_id': DIA_TV_YOUTUBE_ID,
    },
    {
        'id': 'ge_tv_youtube',
        'name': 'ge tv (YouTube)',
        'plot': 'Transmissões esportivas do ge tv no YouTube, sem conta Globo. Disponível somente durante as lives.',
        'youtube_id': 'UCgCKagVhzGnZcuP9bSMgMCg',
    },
    {
        'id': 'tv_pai_eterno',
        'logo': 'tv_pai_eterno',
        'name': 'TV Pai Eterno',
        'plot': 'Sinal ao vivo da TV Pai Eterno, transmitido pelo YouTube.',
        'youtube_id': 'UCumLnAQDlMZ_CVbuGNwkgBg',
    },
    {
        'id': 'tv_aparecida',
        'logo': 'tv_aparecida',
        'name': 'TV Aparecida',
        'plot': 'Sinal ao vivo da TV Aparecida, transmitido pelo YouTube.',
        'youtube_id': 'UCfYrK5JU5EznsnK3wQE7iIg',
    },
    {
        'id': 'novo_tempo',
        'logo': 'novo_tempo',
        'name': 'TV Novo Tempo',
        'plot': 'Sinal ao vivo da TV Novo Tempo, transmitido pelo YouTube.',
        'youtube_id': 'UC_OaSsAydgSIjUtjYn9qLog',
    },
]

MEIO_NORTE_DAYS = {'segunda': 0, 'terca': 1, 'quarta': 2, 'quinta': 3, 'sexta': 4, 'sabado': 5, 'domingo': 6}
MEIO_NORTE_DAY_RE = re.compile(r'<ul[^>]*schedule-list[^>]*id="(\w+)"[^>]*>(.*?)</ul>', re.S)
MEIO_NORTE_ITEM_RE = re.compile(r'data-time="(\d{1,2}:\d{2})".*?<strong>(.*?)</strong>', re.S)
DIA_TV_TEXT_RE = re.compile(r'"shortDescription":("(?:[^"\\]|\\.)*")')
DIA_TV_DAYS = {'segunda': 0, 'terça': 1, 'quarta': 2, 'quinta': 3, 'sexta': 4, 'sábado': 5, 'domingo': 6}
DIA_TV_DAY_RE = re.compile(r'(segunda|terça|quarta|quinta|sexta|sábado|domingo)(?:-feira)?:?', re.I)
DIA_TV_ITEM_RE = re.compile(r'(\d{1,2})h(\d{2})?\s*[-–]\s*(?:ao vivo:\s*)?(.+)', re.I)


def _title_case(title):
    """The site of Meio Norte writes the names in capitals."""
    if not title.isupper():
        return title
    words = title.lower().split()
    return ' '.join(word if index and word in SMALL_WORDS else word.capitalize() for index, word in enumerate(words))


def _parse_meio_norte(page):
    week = {}
    for day, fragment in MEIO_NORTE_DAY_RE.findall(page or ''):
        starts = [
            (clock.zfill(5), _title_case(schedule.clean_text(title)))
            for clock, title in MEIO_NORTE_ITEM_RE.findall(fragment)
        ]
        if day in MEIO_NORTE_DAYS and starts:
            week[MEIO_NORTE_DAYS[day]] = schedule.with_ends(starts)
    return week


def _meio_norte_programs():
    week = schedule.load_week('TV Meio Norte', f'{MEIO_NORTE_SITE}/tv-meionorte', _parse_meio_norte)
    programs = sorted(schedule.programs_around_now(week))
    # The last program of a day goes on until the first one of the next day
    following = [program[0] for program in programs[1:]] + [0]
    return [(start, end or after, title) for (start, end, title), after in zip(programs, following)]


def _parse_dia_tv(page):
    """The week comes in the description of the live video."""
    match = DIA_TV_TEXT_RE.search(page or '')
    week, day = {}, None
    for line in (json.loads(match.group(1)) if match else '').splitlines():
        heading = DIA_TV_DAY_RE.fullmatch(line.strip())
        if heading:
            day = DIA_TV_DAYS[heading.group(1).lower()]
        item = DIA_TV_ITEM_RE.fullmatch(line.strip())
        if item and day is not None and int(item.group(1)) < 24:
            week.setdefault(day, []).append((f'{int(item.group(1)):02}:{item.group(2) or "00"}', item.group(3).strip()))
    return {day: schedule.with_ends(sorted(starts)) for day, starts in week.items()}


def _dia_tv_programs():
    url = f'https://www.youtube.com/channel/{DIA_TV_YOUTUBE_ID}/live'
    programs = schedule.programs_around_now(schedule.load_week('DiaTV', url, _parse_dia_tv))
    longest = DIA_TV_MAX_MINUTES * 60
    return [(start, min(end or start + longest, start + longest), title) for start, end, title in programs]


SCHEDULES = {'tv_meio_norte': _meio_norte_programs, 'dia_tv': _dia_tv_programs}


def _get_programs(channel_id):
    try:
        return SCHEDULES[channel_id]() if channel_id in SCHEDULES else []
    except Exception as exc:
        # A broken guide must not hide the channel
        kodi.log(f'{channel_id}: schedule ignored: {type(exc).__name__}: {exc}')
        return []


def get_live_channels():
    items = streams.build_channel_items(CHANNELS, 'play_others', STUDIO)
    with ThreadPoolExecutor(max_workers=len(SCHEDULES)) as executor:
        schedules = list(executor.map(_get_programs, [item['id'] for item in items]))
    return [streams.apply_schedule(item, programs) for item, programs in zip(items, schedules)]


def play_channel(channel_id, title=''):
    channel = next((entry for entry in CHANNELS if entry['id'] == channel_id), None)
    if channel and channel.get('youtube_id'):
        if not any(not streams.probe_stream(url) for url in channel.get('urls') or []):
            video_id, live_title = streams.find_youtube_channel_live(channel['youtube_id'])
            streams.play_youtube_video(video_id, live_title or title or channel['name'], channel['name'])
            return
    streams.play_hls_channel(CHANNELS, channel_id, channel['name'] if channel else STUDIO, title=title)
