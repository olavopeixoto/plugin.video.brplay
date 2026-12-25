"""Pluto TV live channels, by category, with schedule."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from resources.lib.core import cache, kodi, streams
from resources.lib.pluto import api, choices

STUDIO = 'Pluto TV'
CHANNELS_SECONDS = 6 * 3600
CHANNELS_KEEP_SECONDS = 7 * 24 * 3600
SCHEDULE_SECONDS = 1800
# Pluto accepts at most 24 hours per request
MAX_WINDOW_HOURS = 24
CHANNELS_PER_REQUEST = 50
# Placeholder Pluto publishes where the schedule is not ready yet
NO_INFO_SLUG = 'no-info-available'
# Channels whose colour logo is wrong at Pluto (Euronews Português shows "español")
SOLID_LOGO_IDS = ('619e6614c9d9650007a2b171',)


def _image(images, *kinds):
    by_kind = {image.get('type'): image.get('url') for image in images or []}
    return next((by_kind[kind] for kind in kinds if by_kind.get(kind)), '')


def _download_lineup(country=''):
    query = {'country': country, 'channelIds': '', 'offset': 0, 'limit': 1000, 'sort': 'number:asc'}
    found = {}
    for channel in api.get('channels', '/v2/guide/channels', **query).get('data') or []:
        logos = ('colorLogoPNG', 'solidLogoPNG')
        if channel['id'] in SOLID_LOGO_IDS:
            logos = tuple(reversed(logos))
        found[channel['id']] = {
            'id': api.join_id(country, channel['id']),
            'name': ' '.join((channel.get('name') or '').split()),
            'plot': channel.get('summary') or '',
            'logo': _image(channel.get('images'), *logos),
            'fanart': _image(channel.get('images'), 'featuredImage', 'hero'),
        }
    categories = []
    for category in api.get('channels', '/v2/guide/categories', **query).get('data') or []:
        members = [found[key] for key in category.get('channelIDs') or [] if key in found]
        if members:
            categories.append(
                {
                    'id': category['id'],
                    'name': category.get('name') or STUDIO,
                    'icon': _image(category.get('images'), 'pngImage'),
                    'channels': members,
                }
            )
    listed = {channel['id'] for category in categories for channel in category['channels']}
    others = [channel for channel in found.values() if channel['id'] not in listed]
    if others:
        categories.append({'id': 'others', 'name': kodi.lang(35345), 'icon': '', 'channels': others})
    return categories


def get_lineup(country=''):
    """Return [{id, name, icon, channels}], in Pluto's order; the last known list when Pluto fails."""
    key = cache.make_key('pluto_lineup', 1, *([country] if country else []))
    lineup = cache.get(key, CHANNELS_SECONDS)
    if lineup:
        return lineup
    try:
        lineup = _download_lineup(country)
    except Exception as exc:
        kodi.log(f'Pluto TV: channels unavailable: {type(exc).__name__}: {exc}')
        return cache.get(key, CHANNELS_KEEP_SECONDS) or []
    if lineup:
        cache.set_value(key, lineup)
    return lineup


def _timestamp(value):
    return int(datetime.strptime(value[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc).timestamp())


def _parse_program(entry):
    episode = entry.get('episode') or {}
    if episode.get('slug') == NO_INFO_SLUG:
        return None
    title = ' '.join((entry.get('title') or '').split())
    name = ' '.join((episode.get('name') or '').split())
    if name and name.casefold() != title.casefold():
        title = f'{title}: {name}' if title else name
    if not title:
        return None
    return [_timestamp(entry['start']), _timestamp(entry['stop']), title, episode.get('description') or '']


def _download_programs(request):
    country, start, hours, ids = request
    try:
        data = api.get(
            'channels',
            '/v2/guide/timelines',
            country=country,
            start=time.strftime('%Y-%m-%dT%H:00:00.000Z', time.gmtime(start)),
            channelIds=','.join(api.split_id(value)[1] for value in ids),
            duration=hours * 60,
        )
        return {
            api.join_id(country, channel['channelId']): [
                program for program in map(_parse_program, channel.get('timelines') or []) if program
            ]
            for channel in data.get('data') or []
        }
    except Exception as exc:
        kodi.log(f'Pluto TV: schedule unavailable: {type(exc).__name__}: {exc}')
        return {}


def get_schedules(ids, hours):
    """Return {channel id: [[start, end, title, description], ...]} for the coming hours; one country at a time."""
    if not ids:
        return {}
    key = cache.make_key('pluto_schedule', 1, sorted(ids), hours)
    cached = cache.get(key, SCHEDULE_SECONDS)
    if cached:
        return cached
    country = api.split_id(ids[0])[0]
    api.get_session(country)  # once, before the parallel requests share it
    now = time.time()
    requests = [
        (country, now + offset * 3600, min(MAX_WINDOW_HOURS, hours - offset), ids[first:first + CHANNELS_PER_REQUEST])
        for offset in range(0, hours, MAX_WINDOW_HOURS)
        for first in range(0, len(ids), CHANNELS_PER_REQUEST)
    ]
    by_start = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for part in pool.map(_download_programs, requests):
            for channel_id, programs in part.items():
                # A program that crosses two windows comes in both
                by_start.setdefault(channel_id, {}).update({program[0]: program for program in programs})
    schedules = {channel_id: [programs[start] for start in sorted(programs)] for channel_id, programs in by_start.items()}
    if any(schedules.values()):
        cache.set_value(key, schedules)
    return schedules


def _build_items(channels, hours):
    try:
        schedules = get_schedules([channel['id'] for channel in channels], hours)
    except Exception as exc:
        kodi.log(f'Pluto TV: schedule unavailable: {type(exc).__name__}: {exc}')
        schedules = {}
    items = []
    for channel in channels:
        logo = channel['logo'] or kodi.icon_default()
        item = {
            'is_playable': True,
            'play_action': 'play_pluto',
            'live': True,
            'id': channel['id'],
            'label': f"[B]{channel['name']}[/B]",
            'meta': {
                'title': channel['name'],
                'tvshowtitle': channel['name'],
                'plot': channel['plot'],
                'studio': STUDIO,
                'mediatype': 'episode',
            },
            'art': {
                'icon': logo,
                'thumb': logo,
                'clearlogo': logo,
                'fanart': channel['fanart'] or kodi.fanart_default(),
            },
        }
        items.append(streams.apply_schedule(item, schedules.get(channel['id'])))
    return items


def get_visible_lineup(country=''):
    """The groups and channels the user chose to see; the choices are only for the user's own country."""
    return get_lineup(country) if country else choices.apply(get_lineup())


def _sorted(channels):
    """Alphabetical, unless the user prefers Pluto's own order."""
    from resources.lib.channels import sort_key
    if kodi.setting_int('pluto_order', 0) == 1:
        return list(channels)
    return sorted(channels, key=lambda channel: sort_key(channel['name']))


def get_category_items(country=''):
    """Folders of the live menu: every channel, then one per category."""
    lineup = get_visible_lineup(country)
    if not lineup:
        return []
    total = sum(len(category['channels']) for category in lineup)
    folders = [('', kodi.lang(35216), kodi.media('live.png'), total)]
    folders += [(entry['id'], entry['name'], entry['icon'], len(entry['channels'])) for entry in lineup]
    return [
        {
            'action': 'pluto_channels',
            'params': {'id': category_id, 'title': name, 'country': country},
            'label': f'{name} ({count})',
            'art': {'thumb': icon or kodi.media('live.png'), 'fanart': kodi.fanart_default()},
        }
        for category_id, name, icon, count in folders
    ]


def get_live_channels(category_id='', country=''):
    """Channels of one category, or all of them, in the order the user chose."""
    channels = [
        channel
        for category in get_visible_lineup(country)
        if not category_id or category['id'] == category_id
        for channel in category['channels']
    ]
    return _build_items(_sorted(channels), hours=4)


def get_live_menu(country=''):
    """The live menu as the user chose: folders by group, or every channel in one list."""
    return get_live_channels(country=country) if kodi.setting_int('pluto_layout', 0) == 1 else get_category_items(country)


def get_channels_by_id(ids):
    """Search results: also finds what the user left out of the lists."""
    known = {channel['id']: channel for category in get_lineup() for channel in category['channels']}
    return _build_items([known[key] for key in ids if key in known], hours=4)


def get_tv_channels(hours):
    """The chosen channels for Kodi's TV mode: Pluto's category order, then the order the user chose."""
    lineup = get_visible_lineup()
    single_group = kodi.setting_bool('pluto_tv_single_group', False)
    ids = [channel['id'] for category in lineup for channel in category['channels']]
    schedules = get_schedules(ids, hours)
    items = []
    for category in lineup:
        for channel in _sorted(category['channels']):
            items.append(
                {
                    'play_action': 'play_pluto',
                    'id': channel['id'],
                    'channel_name': channel['name'],
                    'group': STUDIO if single_group else f"{STUDIO} - {category['name']}",
                    'art': {'clearlogo': channel['logo']},
                    'schedule': schedules.get(channel['id']) or [],
                }
            )
    return items
