
import functools
import re
from datetime import timedelta

from resources.lib.core import schedule, streams

CULTURA_SCHEDULE_URL = 'https://cultura.uol.com.br/grade/{date}.html'
# The broadcast day starts around 6 AM, so the early hours belong to the previous day's page
BROADCAST_DAY_START_HOUR = 7
PROGRAM_RE = re.compile(
    r'<a\b[^>]*\btitle="(?P<title>[^"]*)"[^>]*>\s*<img\b[^>]*>\s*'
    r'<time[^>]*>\s*(?P<start>\d{1,2}:\d{2})\s*</time>'
)

CULTURA_CHANNELS = [
    {
        'id': 'tv_cultura',
        'logo': 'tv_cultura',
        'name': 'TV Cultura - Ao Vivo',
        'plot': 'Sinal ao vivo da TV Cultura.',
        'urls': [
            'https://player-tvcultura.stream.uol.com.br/live/tvcultura.m3u8',
        ],
    },
    {
        'id': 'cultura_fast',
        'logo': 'cultura_fast',
        'name': 'Cultura Fast',
        'plot': 'Canal com programas e acervo da TV Cultura.',
        'urls': [
            'https://fpa-gateway.tvcultura.com.br:8181/memfs/606caef0-a290-413d-9f1f-8fcdb3a73831.m3u8',
        ],
    },
]


def _parse_day(page):
    starts = [
        (match.group('start').zfill(5), schedule.clean_text(match.group('title')))
        for match in PROGRAM_RE.finditer(page or '')
    ]
    return schedule.with_ends(starts)


def _load_day(weekday, page):
    entries = _parse_day(page)
    return {weekday: entries} if entries else {}


def _get_programs():
    now = schedule.now_in_brasilia()
    days = [now]
    if now.hour < BROADCAST_DAY_START_HOUR:
        days.append(now - timedelta(days=1))

    week = {}
    for day in days:
        date = day.strftime('%d%m%Y')
        week.update(
            schedule.load_week(
                f'TV Cultura {date}',
                CULTURA_SCHEDULE_URL.format(date=date),
                functools.partial(_load_day, day.weekday()),
            )
        )
    return schedule.programs_around_now(week)


def get_live_channels():
    items = streams.build_channel_items(CULTURA_CHANNELS, 'play_cultura', 'TV Cultura')
    streams.apply_schedule(items[0], _get_programs())
    return items


def play_channel(channel_id, title=''):
    streams.play_hls_channel(CULTURA_CHANNELS, channel_id, 'TV Cultura', title=title)
