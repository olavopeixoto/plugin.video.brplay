"""Pluto TV movies and series on demand, search and playback."""

from resources.lib.core import cache, kodi, noads, stream_server, streams
from resources.lib.pluto import api, live

PAGE_SIZE = 50
CATEGORIES_SECONDS = 6 * 3600
SERIES_SECONDS = 3600
SEARCH_LIMIT = 100
# Without this, inputstream.adaptive can take an ad break in a live channel for the end of the signal
LIVE_MANIFEST_CONFIG = '{"hls_fix_mediasequence":true,"hls_fix_discsequence":true}'


def _cover(item, *ratios):
    covers = {cover.get('aspectRatio'): cover.get('url') for cover in item.get('covers') or []}
    return next((covers[ratio] for ratio in ratios if covers.get(ratio)), '')


def _art(item):
    poster = _cover(item, '347:500')
    wide = _cover(item, '16:9', '4:3') or (item.get('poster16_9') or {}).get('path') or ''
    background = (item.get('featuredImage') or {}).get('path') or wide
    return {
        'thumb': wide if item.get('type') == 'episode' else poster or wide,
        'poster': poster,
        'landscape': wide,
        'fanart': background or kodi.fanart_default(),
    }


def _meta(item, mediatype):
    clip = item.get('clip') or {}
    released = (clip.get('originalReleaseDate') or '')[:10]
    rating = item.get('rating') or ''
    # Self-rated titles come as "A14" or "AL"
    if len(rating) > 1 and rating[0] == 'A':
        rating = rating[1:]
    return {
        'title': ' '.join((item.get('name') or '').split()),
        'plot': item.get('description') or item.get('summary') or '',
        'duration': int((item.get('originalContentDuration') or item.get('duration') or 0) / 1000),
        'year': released[:4],
        'firstaired': released if mediatype == 'episode' else '',
        'mpaa': rating,
        'cast': clip.get('actors') or [],
        'directors': clip.get('directors') or [],
        'studio': live.STUDIO,
        'mediatype': mediatype,
    }


def _playable(item, mediatype):
    meta = _meta(item, mediatype)
    return {
        'is_playable': True,
        'play_action': 'play_pluto_vod',
        'id': item['_id'],
        'label': meta['title'],
        'meta': meta,
        'art': _art(item),
    }


def _title_item(item):
    if item.get('type') == 'series':
        meta = _meta(item, 'tvshow')
        return {
            'action': 'pluto_series',
            'params': {'id': item['_id'], 'title': meta['title']},
            'label': meta['title'],
            'meta': meta,
            'art': _art(item),
        }
    return _playable(item, 'movie')


def get_categories():
    key = cache.make_key('pluto_vod_categories', 1)
    categories = cache.get(key, CATEGORIES_SECONDS)
    if not categories:
        data = api.get('vod', '/v4/vod/categories', includeItems='false', offset=1000, page=1, sort='number:asc')
        categories = [[entry['_id'], entry.get('name') or ''] for entry in data.get('categories') or []]
        cache.set_value(key, categories)
    return [
        {
            'action': 'pluto_vod_category',
            'params': {'id': category_id, 'title': name},
            'label': name,
            'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
        }
        for category_id, name in categories
        if name
    ]


def get_category(category_id, title='', page=1):
    if not api.is_id(category_id):
        return []
    data = api.get('vod', f'/v4/vod/categories/{category_id}/items', offset=PAGE_SIZE, page=page)
    items = [_title_item(item) for item in data.get('items') or []]
    if items and page * PAGE_SIZE < (data.get('totalItemsCount') or 0):
        items.append(
            {
                'action': 'pluto_vod_category',
                'params': {'id': category_id, 'title': title, 'page': page + 1},
                'label': f'{kodi.lang(34136)} ({page + 1})',
                'art': {'thumb': kodi.media('next.png'), 'fanart': kodi.fanart_default()},
            }
        )
    return items


def _load_series(series_id):
    key = cache.make_key('pluto_series', series_id, 1)
    series = cache.get(key, SERIES_SECONDS)
    if not series:
        series = api.get('vod', f'/v4/vod/series/{series_id}/seasons', offset=1000, page=1)
        cache.set_value(key, series)
    return series


def _episode_item(episode, series_name):
    item = _playable(episode, 'episode')
    season, number = episode.get('season'), episode.get('number')
    item['meta'].update(tvshowtitle=series_name, season=season, episode=number)
    if season is not None and number is not None:
        item['label'] = f"{season}x{number:02d}. {item['label']}"
    return item


def get_series(series_id, season_number=None):
    """Seasons of a series, or the episodes when a season is given or there is only one."""
    if not api.is_id(series_id):
        return []
    series = _load_series(series_id)
    name = series.get('name') or ''
    seasons = [season for season in series.get('seasons') or [] if season.get('episodes')]
    if season_number is None and len(seasons) > 1:
        return [
            {
                'action': 'pluto_series',
                'params': {'id': series_id, 'season': season['number'], 'title': name},
                'label': f"{kodi.lang(35217)} {season['number']}",
                'meta': {
                    'title': f"{kodi.lang(35217)} {season['number']}",
                    'tvshowtitle': name,
                    'season': season['number'],
                    'plot': series.get('description') or series.get('summary') or '',
                    'mediatype': 'season',
                },
                'art': {**_art(series), 'thumb': _art(season['episodes'][0])['poster'] or _art(series)['thumb']},
            }
            for season in seasons
        ]
    return [
        _episode_item(episode, name)
        for season in seasons
        if season_number is None or season['number'] == season_number
        for episode in season['episodes']
    ]


def search(query):
    """Channels, movies and series that match, in this order."""
    found = api.get('search', '/v1/search', q=query, limit=SEARCH_LIMIT).get('data') or []

    def ids(*types):
        return list(dict.fromkeys(entry['id'] for entry in found if entry.get('type') in types))

    items = live.get_channels_by_id(ids('channel'))
    titles = ids('movie', 'series') if kodi.setting_bool('pluto_vod', True) else []
    for first in range(0, len(titles), PAGE_SIZE):
        details = api.get('vod', '/v4/vod/items', ids=','.join(titles[first:first + PAGE_SIZE]))
        by_id = {item['_id']: item for item in details or []}
        items.extend(_title_item(by_id[key]) for key in titles[first:first + PAGE_SIZE] if key in by_id)
    return items


def play(kind, item_id, title=''):
    """Open a live channel (kind 'channel') or a movie or episode (kind 'episode')."""
    title = title or live.STUDIO
    country, item_id = api.split_id(item_id)
    if not api.is_id(item_id):
        kodi.notify(kodi.lang(34101), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item(title), succeeded=False)
        return
    try:
        url = api.stream_url(kind, item_id, country)
    except Exception as exc:
        kodi.log(f'Pluto TV: session unavailable: {type(exc).__name__}: {exc}')
        streams.notify_channel_down(title, kodi.lang(35313))
        return
    # Live channels always pass through the server, which is what keeps them on air at the advertisements
    local = ''
    if kind == 'channel':
        local = stream_server.local_url(stream_server.LIVE, item_id, url, country)
    elif noads.cuts_ads():
        local = stream_server.local_url(stream_server.FILM, item_id, url)
    streams.play_custom_hls(
        url,
        title,
        live.STUDIO,
        referer=f'{api.SITE}/',
        origin=api.SITE,
        manifest_config=LIVE_MANIFEST_CONFIG if kind == 'channel' else '',
        local_url=local,
    )
