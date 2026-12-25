
import re

from resources.lib.core import kodi, schedule, streams

CNN_CHANNEL_ID = 'UCvdwhh_fDyWccR42-rReZLw'
CNN_SCHEDULE_URL = 'https://conteudos.cnnbrasil.com.br/programacao/'

SCHEDULE_DAYS = {'segunda a sexta': (0, 1, 2, 3, 4), 'sábado': (5,), 'domingo': (6,)}
HEADING_RE = re.compile(r'<h([1-6])\b[^>]*>(.*?)</h\1>', re.S)
PROGRAM_RE = re.compile(r'(?P<title>.+?)\s*Às\s+(?P<times>\d{1,2}:\d{2}(?:\s*/\s*\d{1,2}:\d{2})*)')


def _parse_schedule(page):
    """Read the CNN Brasil tab, which comes before the CNN Money one and lists only start times."""
    starts = {}
    days = ()
    for _, fragment in HEADING_RE.findall(page or ''):
        text = schedule.clean_text(fragment)
        section = SCHEDULE_DAYS.get(text.lower())
        if section:
            if section[0] in starts:
                break
            days = section
            continue
        match = PROGRAM_RE.match(text)
        if match:
            for clock in re.findall(r'\d{1,2}:\d{2}', match.group('times')):
                for day in days:
                    starts.setdefault(day, []).append((clock.zfill(5), match.group('title')))

    week = {}
    for day, programs in starts.items():
        programs.sort()
        week[day] = schedule.with_ends(programs)
    return week


def get_live_channels():
    items = [
        {
            'is_playable': True,
            'play_action': 'play_cnn',
            'live': True,
            'id': 'cnn_brasil',
            'label': '[B]CNN Brasil - Ao Vivo[/B]',
            'meta': {
                'title': 'CNN Brasil - Ao Vivo',
                'tvshowtitle': 'CNN Brasil - Ao Vivo',
                'plot': 'Sinal ao vivo da CNN Brasil, transmitido pelo YouTube.',
                'studio': 'CNN Brasil',
                'mediatype': 'episode',
            },
            'art': {
                'icon': kodi.channel_logo('cnn_brasil'),
                'thumb': kodi.channel_logo('cnn_brasil'),
                'clearlogo': kodi.channel_logo('cnn_brasil'),
                'fanart': kodi.fanart_default(),
            },
        }
    ]
    week = schedule.load_week('CNN Brasil', CNN_SCHEDULE_URL, _parse_schedule)
    streams.apply_schedule(items[0], schedule.programs_around_now(week))
    return items


def play_channel(channel_id, title=''):
    # The page of the site mixes the live broadcast with recorded videos, without telling them apart
    video_id, live_title = streams.find_youtube_channel_live(CNN_CHANNEL_ID)
    streams.play_youtube_video(
        video_id,
        live_title or title or 'CNN Brasil - Ao Vivo',
        'CNN Brasil',
    )
