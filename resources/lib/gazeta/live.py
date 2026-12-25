
import re

from resources.lib.core import kodi, schedule, streams

# Official TV Gazeta SP channel on YouTube (@tvgazetaoficial)
GAZETA_YT_CHANNEL_ID = 'UCwQ6N3gJGWFG8bXgaxkedIw'
GAZETA_SCHEDULE_URL = 'https://www.tvgazeta.com.br/grade/'

WEEKDAYS = {'seg': 0, 'ter': 1, 'qua': 2, 'qui': 3, 'sex': 4, 'sab': 5, 'dom': 6}
SCHEDULE_RE = re.compile(
    r'<ul[^>]*\bdata-dia="(?P<day>\w+)"[^>]*>'
    r'|<div class="horario">\s*(?P<start>\d{1,2}:\d{2})\s*-\s*(?P<end>\d{1,2}:\d{2})\s*</div>'
    r'\s*<div class="programa">(?P<title>.*?)</div>',
    re.S,
)


def _parse_schedule(page):
    week = {}
    entries = None
    for match in SCHEDULE_RE.finditer(page or ''):
        if match.group('day'):
            weekday = WEEKDAYS.get(match.group('day'))
            entries = None if weekday is None else week.setdefault(weekday, [])
        elif entries is not None:
            entries.append([match.group('start'), match.group('end'), schedule.clean_text(match.group('title'))])
    return {day: programs for day, programs in week.items() if programs}


def get_live_channels():
    items = [
        {
            'is_playable': True,
            'play_action': 'play_gazeta',
            'live': True,
            'id': 'gazeta_sp',
            'label': '[B]TV Gazeta SP - Ao Vivo[/B]',
            'meta': {
                'title': 'TV Gazeta SP - Ao Vivo',
                'tvshowtitle': 'TV Gazeta SP - Ao Vivo',
                'plot': 'Sinal ao vivo da TV Gazeta, transmitido pelo YouTube.',
                'studio': 'TV Gazeta',
                'mediatype': 'episode',
            },
            'art': {
                'icon': kodi.channel_logo('tv_gazeta'),
                'thumb': kodi.channel_logo('tv_gazeta'),
                'clearlogo': kodi.channel_logo('tv_gazeta'),
                'fanart': kodi.fanart_default(),
            },
        }
    ]
    week = schedule.load_week('TV Gazeta', GAZETA_SCHEDULE_URL, _parse_schedule)
    streams.apply_schedule(items[0], schedule.programs_around_now(week))
    return items


def play_channel(channel_id, title=''):
    video_id, live_title = streams.find_youtube_channel_live(GAZETA_YT_CHANNEL_ID)
    streams.play_youtube_video(
        video_id,
        live_title or title or 'TV Gazeta SP - Ao Vivo',
        'TV Gazeta',
        # The AAC-LC track of this broadcast never starts playing in Kodi; the HE-AAC one works
        preferred_audio='HE-AAC',
    )
