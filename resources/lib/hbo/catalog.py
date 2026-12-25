"""HBO Max menus: the sections, rails, series and search of the app."""

from resources.lib.core import cache, kodi
from resources.lib.hbo import api

STUDIO = 'HBO Max'
# Sections of the app that have an entry of their own here
OWN_ENTRIES = ('search-menu-item', 'my-stuff-menu-item')
# Kinds of rail shown open in the page, instead of as a folder
OPEN_RAILS = ('tab-group',)
HERO = 'hero'
SERIES_TYPES = ('SERIES', 'TOPICAL', 'MINISERIES')


def _folder(action, label, art=None, meta=None, **params):
    return {
        'action': action,
        'params': params,
        'label': label,
        'meta': meta or {},
        'art': {'fanart': kodi.fanart_default(), **(art or {'thumb': kodi.media('ondemand.png')})},
    }


def _art(images):
    by_kind = {image['kind']: image['src'] for image in images or [] if image.get('kind') and image.get('src')}

    def first(*kinds, width=600):
        source = next((by_kind[kind] for kind in kinds if kind in by_kind), '')
        return f'{source}?w={width}' if source else ''

    poster = first('poster-with-logo')
    wide = first('cover-artwork-horizontal', 'default', 'default-wide')
    return {
        'poster': poster,
        'thumb': poster or first('cover-artwork-square', 'default', 'cover-artwork'),
        'landscape': wide,
        'clearlogo': first('logo-centered', 'content-logo-monochromatic', 'logo-left'),
        'fanart': first('default', 'default-wide', width=1920) or kodi.fanart_default(),
    }


def _meta(data, mediatype):
    date = (data.get('premiereDate') or data.get('airDate') or '')[:10]
    return {
        'title': data.get('name', ''),
        'plot': data.get('longDescription') or data.get('description') or '',
        'studio': (data.get('primaryChannel') or {}).get('name') or STUDIO,
        'genres': [genre.get('name') for genre in data.get('txGenres') or [] if genre.get('name')],
        'mpaa': next((rating.get('code') for rating in data.get('ratings') or [] if rating.get('code')), ''),
        'firstaired': date,
        'year': date[:4],
        'mediatype': mediatype,
    }


def _playable(play_id, label, meta, art, live=False):
    return {
        'is_playable': True,
        'play_action': 'play_hbo',
        'live': live,
        'id': play_id,
        'label': label,
        'meta': meta,
        'art': art,
    }


def _show_item(show):
    name, art = show.get('name', ''), _art(show.get('images'))
    if show.get('showType') in SERIES_TYPES:
        return _folder('hbo_series', name, art, _meta(show, 'tvshow'), id=show['id'], title=name)
    return _playable(f"show:{show['id']}", name, _meta(show, 'movie'), art)


def _video_item(video, in_series):
    show, edit = video.get('show') or {}, video.get('edit') or {}
    name = video.get('name', '')
    if not edit.get('id'):
        # Some answers leave out the version to play; the series page has it
        return _show_item(show) if show.get('name') else None
    is_episode = video.get('videoType') == 'EPISODE'
    meta = _meta(video, 'episode' if is_episode else 'video')
    meta['duration'] = int(edit.get('duration') or 0) // 1000
    art = _art(video.get('images'))
    if is_episode:
        season, number = video.get('seasonNumber'), video.get('episodeNumber')
        meta.update(season=season, episode=number, tvshowtitle=show.get('name', ''))
        # The still of the episode, not the poster of the series
        art['thumb'] = art['landscape'] or art['thumb']
        label = f'{number}. {name}' if in_series else f"{show.get('name', '')} - T{season} E{number}: {name}"
    else:
        label = name
    return _playable(f"edit:{edit['id']}", label, meta, art, live=video.get('broadcastType') == 'LIVE')


def _item(entry, in_series=False):
    """Return the menu entry for one card of a rail, or None for what has no use here."""
    if entry.get('show'):
        return _show_item(entry['show'])
    if entry.get('video'):
        return _video_item(entry['video'], in_series)
    if entry.get('collection'):
        rail = entry['collection']
        return _folder('hbo_collection', rail['title'], id=rail['id'], title=rail['title']) if rail.get('title') else None
    for kind in ('taxonomyNode', 'channel', 'link'):
        data = entry.get(kind)
        if not data:
            continue
        routes = data.get('routes') or data.get('linkedContentRoutes') or (data.get('linkedContent') or {}).get('routes') or []
        address = next((route.get('url') for route in routes if route.get('url')), '')
        title = data.get('title') or (data.get('linkedContent') or {}).get('title') or (
            data.get('name') if kind != 'link' else ''
        )
        if address and title:
            return _folder('hbo_page', title, _art(data.get('images')), route=address, title=title)
    return None


def _items(entries, in_series=False):
    return [item for item in (_item(entry, in_series) for entry in entries or []) if item]


def _paged(data, action, params, page, in_series=False):
    items = _items(data.get('items'), in_series)
    if page < (data.get('meta') or {}).get('itemsTotalPages', 1):
        items.append(
            _folder(action, kodi.lang(34136), {'thumb': kodi.media('next.png')}, **{**params, 'page': page + 1})
        )
    return items


def get_root():
    items = []
    if not api.is_signed_in():
        items.append(_folder('hbo_sign_in', kodi.lang(35243), {'thumb': kodi.media('tools.png')}))
    items.extend(_folder('hbo_page', title, route=address, title=title) for title, address in _sections())
    items.append(_folder('hbo_search', kodi.lang(35285), {'thumb': kodi.media('search.png')}))
    if api.is_signed_in():
        title = kodi.lang(35286)
        items.append(_folder('hbo_page', title, {'thumb': kodi.media('favorites.png')}, route='/my-stuff', title=title))
        name = api.load_session().get('profile_name') or ''
        label = f'{kodi.lang(35245)} - {name}' if name else kodi.lang(35245)
        items.append(_folder('hbo_choose_profile', label, {'thumb': kodi.media('tools.png')}))
    return items


def _sections():
    key = cache.make_key('hbo_sections', 1, api.load_session().get('profile_name') or '')
    sections = cache.get(key, 6 * 3600)
    if sections:
        return sections
    sections = []
    for entry in api.collection('web-menu-bar').get('items') or []:
        section = entry.get('collection') or {}
        if entry.get('hidden') or section.get('name') in OWN_ENTRIES or not section.get('title'):
            continue
        link = next((card['link'] for card in section.get('items') or [] if card.get('link')), {})
        address = next((route.get('url') for route in link.get('linkedContentRoutes') or [] if route.get('url')), '')
        if address:
            sections.append([section['title'], address])
    cache.set_value(key, sections)
    return sections


def get_page(address):
    items = []
    for entry in api.route(address).get('items') or []:
        rail = entry.get('collection') or {}
        kind = (rail.get('component') or {}).get('id')
        if kind == HERO and len(rail.get('items') or []) > 1:
            items.append(_folder('hbo_collection', kodi.lang(35287), id=rail['id'], title=kodi.lang(35287)))
        elif kind in OPEN_RAILS or (rail and not rail.get('title')):
            items.extend(_items(rail.get('items')))
        elif rail.get('title'):
            items.append(_folder('hbo_collection', rail['title'], id=rail['id'], title=rail['title']))
    return items


def get_collection(collection_id, title='', page=1):
    data = api.collection(collection_id, page)
    return _paged(data, 'hbo_collection', {'id': collection_id, 'title': title}, page)


def get_series(show_id, title='', season=None, page=1):
    if season is None:
        show = api.show(show_id)
        art, title = _art(show.get('images')), show.get('name') or title
        seasons = sorted(
            (entry for entry in show.get('seasons') or [] if (entry.get('videoCountByType') or {}).get('EPISODE')),
            key=lambda entry: entry.get('seasonNumber') or 0,
        )
        if len(seasons) != 1:
            return [
                _folder(
                    'hbo_series',
                    f"{kodi.lang(35217)} {entry.get('displayName') or entry['seasonNumber']}",
                    art,
                    {**_meta(show, 'season'), 'season': entry['seasonNumber'], 'tvshowtitle': title},
                    id=show_id,
                    title=title,
                    season=entry['seasonNumber'],
                )
                for entry in seasons
            ]
        season = seasons[0]['seasonNumber']
    params = {'id': show_id, 'title': title, 'season': season}
    return _paged(api.episodes(show_id, season, page), 'hbo_series', params, page, in_series=True)


def search(query, page=1):
    return _paged(api.search(query, page), 'hbo_search', {'q': query}, page)
