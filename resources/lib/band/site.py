
"""Open content of band.com.br: live stations, schedule and videos, all published without sign-in."""

import json
import re
import uuid
from datetime import timedelta
from urllib.parse import urlsplit

from resources.lib.core import cache, config, http_client, kodi, schedule

SITE_URL = 'https://www.band.com.br'
SITE_REFERER = f'{SITE_URL}/'
PROGRAMMING_URL = f'{SITE_URL}/api/programming'
VIDEOS_URL = f'{SITE_URL}/ultimos-videos'
VIDEOS_LAST_PAGE = 100
VIDEOS_CACHE_SECONDS = 600
PROGRAMMING_CACHE_SECONDS = 600

# Player embedded in the band.com.br pages
PLAYER_URL = 'https://beyond.spalla.io'
PLAYER_VERSION = '1.3.9'
PLAYER_ALLOWED = ('ok', 'sessao-autorizada', 'user-agent-liberado')

_NEXT_DATA = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
_PAGE_VIDEO = re.compile(r'/player/\?video=([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})')


def _get(url, timeout=8, **params):
    headers = {'User-Agent': config.DEFAULT_USER_AGENT, 'Referer': SITE_REFERER}
    return http_client.request('GET', url, params=params or None, headers=headers, timeout=timeout)


def resolve_stream(kind, content_id, page_url):
    """Ask the site's player for a stream; return (url, error)."""
    session = {'_v': PLAYER_VERSION, 'uid': str(uuid.uuid4())}
    try:
        resp = _get(
            f'{PLAYER_URL}/cache/auth/{content_id}', **session, **{kind: content_id}, r=page_url, i='1', wv='0'
        )
        access = resp.json() if resp.ok else {}
        if access.get('status') not in PLAYER_ALLOWED or access.get('gated'):
            return '', access.get('status') or f'HTTP {resp.status_code}'

        resp = _get(f'{PLAYER_URL}/cache/config/{content_id}', **session)
        data = resp.json() if resp.ok else {}
        servers = sorted(data.get('lm_live_cdns') or [], key=lambda server: server.get('Peso') or 0)
        if not servers:
            return '', f'HTTP {resp.status_code}'
        url = f"{servers[0]['URL']}{content_id}/playlist.m3u8"
        if data.get('lm_live_jwt'):
            url += f"?sjwt={data.get('lm_live_jwt_token')}&uid={session['uid']}"
        return url, ''
    except Exception as exc:
        kodi.log(f'Band: player unavailable for {content_id}: {type(exc).__name__}')
        return '', kodi.lang(35313)


def _program_times(start_clock, end_clock, now):
    """Turn the clock times of a daily schedule into timestamps on the day closest to now."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def at(clock):
        hours, minutes = clock.split(':')[:2]
        return midnight + timedelta(hours=int(hours), minutes=int(minutes))

    start, end = at(start_clock), at(end_clock)
    if end <= start:
        end += timedelta(days=1)
    if start - now > timedelta(hours=12):
        start, end = start - timedelta(days=1), end - timedelta(days=1)
    elif now - end > timedelta(hours=12):
        start, end = start + timedelta(days=1), end + timedelta(days=1)
    return int(start.timestamp()), int(end.timestamp())


def get_programs(region_id):
    """Return [(start, end, title), ...] around now for a region of the site's schedule."""
    key = cache.make_key('band_programming', region_id, 1)
    entries = cache.get(key, PROGRAMMING_CACHE_SECONDS)
    if not entries:
        try:
            resp = _get(PROGRAMMING_URL, timeout=6, region=region_id)
            entries = [
                [item['startTime'], item['endTime'], item['title'].strip()]
                for item in (resp.json().get('items') if resp.ok else None) or []
                if item.get('startTime') and item.get('endTime') and item.get('title')
            ]
        except Exception as exc:
            kodi.log(f'Band: schedule unavailable: {type(exc).__name__}')
            entries = []
        if entries:
            cache.set_value(key, entries)

    now = schedule.now_in_brasilia()
    programs = []
    for start_clock, end_clock, title in entries:
        try:
            programs.append((*_program_times(start_clock, end_clock, now), title))
        except ValueError:
            continue
    return programs


def _parse_videos(page_html):
    """Read the video cards from the data embedded in a listing page."""
    data = ''.join(json.loads(chunk) for chunk in _NEXT_DATA.findall(page_html or ''))
    start = data.find('"items":[{"id"')
    if start < 0:
        return []
    cards = json.JSONDecoder().raw_decode(data, start + len('"items":'))[0]
    return [
        {
            'path': urlsplit(card['url']).path,
            'title': (card.get('tituloConteudo') or card.get('tituloConteudoCapa') or '').strip(),
            'category': card.get('categoria') or '',
            'thumb': (card.get('images') or {}).get('full') or '',
        }
        for card in cards
        if urlsplit(card.get('url') or '').netloc in ('', 'www.band.com.br')
    ]


def get_videos(page):
    """Return the video cards of one page of the latest videos."""
    key = cache.make_key('band_videos', page, 1)
    videos = cache.get(key, VIDEOS_CACHE_SECONDS)
    if not videos:
        try:
            resp = _get(VIDEOS_URL if page <= 1 else f'{VIDEOS_URL}/page/{page}', timeout=12)
            videos = [video for video in _parse_videos(resp.text if resp.ok else '') if video['title']]
            kodi.log(f'Band: videos HTTP {resp.status_code}, {len(videos)} item(s)')
        except Exception as exc:
            kodi.log(f'Band: videos unavailable: {type(exc).__name__}')
            videos = []
        if videos:
            cache.set_value(key, videos)
    return videos


def resolve_video(path):
    """Return (stream url, error) for the video of a band.com.br page."""
    page_url = f"{SITE_URL}/{path.lstrip('/')}"
    try:
        resp = _get(page_url, timeout=12)
    except Exception as exc:
        kodi.log(f'Band: video page unavailable: {type(exc).__name__}')
        return '', kodi.lang(35313)
    if not resp.ok:
        return '', f'HTTP {resp.status_code}'
    match = _PAGE_VIDEO.search(resp.text or '')
    return resolve_stream('video', match.group(1), page_url) if match else ('', kodi.lang(35323))
