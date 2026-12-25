
from resources.lib.core import config, kodi
from resources.lib.globo import auth, client, queries


def _clean_high_res_url(url):
    if not url:
        return ''
    parts = url.split('https://')
    if len(parts) > 2:
        return 'https://' + parts[-1]
    return url


def get_vod_root():
    home_id = (
        'home-assinante'
        if auth.is_subscribed()
        else ('home-free' if auth.is_logged_in() else 'home-anonimo')
    )
    items = [
        {
            'action': 'page',
            'params': {'id': home_id, 'type': 'HOME'},
            'label': kodi.lang(34135),
            'art': {'thumb': kodi.media('featured.png'), 'fanart': kodi.fanart_default()},
        },
        {
            'action': 'categories',
            'params': {},
            'label': kodi.lang(35016),
            'art': {'thumb': kodi.media('globoplay.png'), 'fanart': kodi.fanart_default()},
        },
    ]
    if auth.is_subscribed():
        items.append(
            {
                'action': 'page',
                'params': {'id': 'home-noveleiros', 'type': 'HOME'},
                'label': kodi.lang(34169),
                'art': {'thumb': kodi.media('globoplay.png'), 'fanart': kodi.fanart_default()},
            }
        )
    if kodi.setting_bool('enable_paid_channels', True):
        items.append(
            {
                'action': 'channels',
                'params': {},
                'label': kodi.lang(35017),
                'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
            }
        )
    items.append(
        {
            'action': 'search',
            'params': {},
            'label': kodi.lang(35238),
            'art': {'thumb': kodi.media('search.png'), 'fanart': kodi.fanart_default()},
        }
    )
    # Afterwards the account is in the settings
    if not auth.is_logged_in():
        items.append(
            {
                'action': 'globo_sign_in',
                'params': {},
                'label': kodi.lang(35243),
                'art': {'thumb': kodi.media('tools.png'), 'fanart': kodi.fanart_default()},
            }
        )
    return items


def get_categories(page=1):
    payload = client.graphql(
        queries.CATEGORIES,
        variables={'page': int(page), 'perPage': config.PAGE_SIZE},
        operation_name='getCategories',
        cache_seconds=3600,
    )
    categories = (payload.get('data') or {}).get('categories') or {}
    items = []
    for res in categories.get('resources') or []:
        nav = res.get('navigation') or {}
        identifier = nav.get('identifier')
        if not identifier:
            continue
        fanart = _clean_high_res_url(res.get('background')) or kodi.fanart_default()
        items.append(
            {
                'action': 'page',
                'params': {'id': identifier, 'type': 'CATEGORIES'},
                'label': res.get('name') or identifier,
                'art': {'thumb': fanart, 'fanart': fanart},
            }
        )
    return items


def get_channels(page=1):
    payload = client.graphql(
        queries.CHANNELS_LIST,
        variables={'page': int(page), 'perPage': 200},
        operation_name='getChannelsList',
        cache_seconds=3600,
    )
    resources = ((payload.get('data') or {}).get('broadcastChannels') or {}).get('resources') or []
    items = []
    for ch in resources:
        if str(ch.get('id')) == '196' or not ch.get('pageIdentifier'):
            continue
        logo = ch.get('trimmedLogo') or ch.get('logo') or kodi.media('ondemand.png')
        items.append(
            {
                'action': 'page',
                'params': {'id': ch['pageIdentifier'], 'type': 'CHANNELS'},
                'label': ch.get('name') or ch['pageIdentifier'],
                'art': {'thumb': logo, 'icon': logo, 'fanart': kodi.fanart_default()},
            }
        )
    return items


def get_page(page_id, page_type='CATEGORIES'):
    payload = client.graphql(
        queries.PAGE,
        variables={'id': page_id, 'type': page_type},
        operation_name='getPage',
        cache_seconds=1800,
    )
    page_data = (payload.get('data') or {}).get('page') or {}
    offers = page_data.get('offerItems') or []

    items = []
    for offer in offers:
        comp_type = offer.get('componentType') or ''
        title = offer.get('title') or offer.get('headline') or ''
        if comp_type in ('CHANNELSLOGO', 'TAKEOVER', 'SIMULCAST') or not title:
            continue
        if title.lower().startswith('agora n') or title.lower() in ('assista ao vivo', 'categorias'):
            continue
        offer_id = offer.get('offerId')
        if not offer_id:
            continue
        items.append(
            {
                'action': 'offer',
                'params': {'id': offer_id},
                'label': title,
                'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
            }
        )
    return items


def get_offer(offer_id, page=1):
    payload = client.graphql(
        queries.OFFER,
        variables={'id': offer_id, 'page': int(page), 'perPage': config.PAGE_SIZE},
        operation_name='getOffer',
        cache_seconds=1800,
    )
    offer = (payload.get('data') or {}).get('genericOffer') or {}
    page_obj = offer.get('paginatedItems') or offer.get('items') or {}
    items = _map_resources(page_obj.get('resources') or [])
    if page_obj.get('hasNextPage') and page_obj.get('nextPage'):
        items.append(_next_page_item('offer', {'id': offer_id, 'page': page_obj['nextPage']}, page_obj['nextPage']))
    return items


def get_title(title_id, page=1):
    payload = client.graphql(
        queries.TITLE_DETAILS,
        variables={'titleId': title_id, 'page': int(page), 'perPage': config.PAGE_SIZE},
        operation_name='getTitle',
        cache_seconds=1800,
    )
    title = (payload.get('data') or {}).get('title') or {}
    if not title:
        return []

    cover = title.get('cover') or {}
    fanart = cover.get('landscape') or cover.get('web') or kodi.fanart_default()
    poster = (title.get('poster') or {}).get('web')
    structure = title.get('structure') or {}
    typename = structure.get('__typename') or ''
    items = []

    if typename == 'FilmPlaybackStructure' or 'videoPlayback' in structure:
        video = structure.get('videoPlayback') or {}
        if video.get('id'):
            items.append(
                {
                    'is_playable': True,
                    'id': str(video['id']),
                    'label': video.get('headline') or title.get('headline') or 'Video',
                    'meta': {
                        'title': video.get('headline') or title.get('headline'),
                        'plot': video.get('description') or title.get('description'),
                        'duration': int((video.get('duration') or 0) / 1000),
                        'year': title.get('releaseYear'),
                        'genres': title.get('genresNames') or [],
                        'countries': title.get('countries') or [],
                        'directors': title.get('directorsNames') or [],
                        'cast': title.get('castNames') or [],
                        'mpaa': title.get('contentRating'),
                        'mediatype': 'movie',
                    },
                    'art': {'poster': poster, 'thumb': video.get('thumb') or fanart, 'fanart': fanart},
                }
            )
    elif typename == 'SeasonedStructure' or 'seasons' in structure:
        seasons_obj = structure.get('seasons') or {}
        seasons = seasons_obj.get('resources') if isinstance(seasons_obj, dict) else (seasons_obj or [])
        if len(seasons) == 1:
            season = seasons[0]
            ep_page = season.get('episodes') or {}
            items.extend(
                _map_episodes(
                    ep_page.get('resources') or [],
                    title.get('headline'),
                    fanart,
                    poster,
                    season_number=season.get('number'),
                )
            )
            if ep_page.get('hasNextPage') and ep_page.get('nextPage'):
                items.append(
                    _next_page_item(
                        'episodes',
                        {
                            'title_id': title_id,
                            'season_id': season.get('id') or str(season.get('number', 1)),
                            'page': ep_page['nextPage'],
                        },
                        ep_page['nextPage'],
                    )
                )
        else:
            for season in seasons or []:
                season_id = season.get('id') or str(season.get('number', ''))
                if not season_id:
                    continue
                number = season.get('number')
                total = season.get('totalEpisodes')
                label = f"{kodi.lang(35217)} {number}" if number is not None else kodi.lang(35217)
                if total:
                    label = f'{label} ({total})'
                items.append(
                    {
                        'action': 'episodes',
                        'params': {'title_id': title_id, 'season_id': str(season_id), 'page': 1},
                        'label': label,
                        'meta': {
                            'title': label,
                            'tvshowtitle': title.get('headline'),
                            'plot': title.get('description'),
                            'season': number,
                            'mediatype': 'season',
                        },
                        'art': {'poster': poster, 'thumb': poster or fanart, 'fanart': fanart},
                    }
                )
    elif typename in ('EpisodeListStructure', 'EpisodeList') or 'episodes' in structure:
        ep_page = structure.get('episodes') or {}
        ep_resources = ep_page.get('resources') or []
        if not ep_resources:
            ep_page = structure.get('excerpts') or {}
            ep_resources = ep_page.get('resources') or []
        items.extend(_map_episodes(ep_resources, title.get('headline'), fanart, poster))
        if ep_page.get('hasNextPage') and ep_page.get('nextPage'):
            items.append(
                _next_page_item('title', {'id': title_id, 'page': ep_page['nextPage']}, ep_page['nextPage'])
            )

    # Fallback for single-video titles with originVideoId
    if not items and title.get('originVideoId'):
        items.append(
            {
                'is_playable': True,
                'id': str(title['originVideoId']),
                'label': title.get('headline') or 'Video',
                'meta': {
                    'title': title.get('headline'),
                    'plot': title.get('description'),
                    'year': title.get('releaseYear'),
                    'genres': title.get('genresNames') or [],
                    'countries': title.get('countries') or [],
                    'directors': title.get('directorsNames') or [],
                    'cast': title.get('castNames') or [],
                    'mpaa': title.get('contentRating'),
                    'mediatype': 'movie',
                },
                'art': {'poster': poster, 'thumb': poster or fanart, 'fanart': fanart},
            }
        )

    return items


def get_season_episodes(title_id, season_id, page=1):
    payload = client.graphql(
        queries.SEASON_EPISODES,
        variables={
            'titleId': title_id,
            'page': int(page),
            'perPage': config.PAGE_SIZE,
        },
        operation_name='getSeasonEpisodes',
        cache_seconds=1800,
    )
    title = (payload.get('data') or {}).get('title') or {}
    cover = title.get('cover') or {}
    fanart = cover.get('landscape') or cover.get('web') or kodi.fanart_default()
    poster = (title.get('poster') or {}).get('web')
    seasons_obj = ((title.get('structure') or {}).get('seasons')) or {}
    seasons = seasons_obj.get('resources') if isinstance(seasons_obj, dict) else (seasons_obj or [])

    target = str(season_id or '')
    season = next(
        (s for s in seasons if str(s.get('id', '')) == target or str(s.get('number', '')) == target),
        seasons[0] if seasons else {},
    )
    ep_page = (season or {}).get('episodes') or {}

    items = _map_episodes(
        ep_page.get('resources') or [],
        title.get('headline'),
        fanart,
        poster=poster,
        season_number=(season or {}).get('number'),
    )
    if ep_page.get('hasNextPage') and ep_page.get('nextPage'):
        items.append(
            _next_page_item(
                'episodes',
                {'title_id': title_id, 'season_id': season_id, 'page': ep_page['nextPage']},
                ep_page['nextPage'],
            )
        )
    return items


def search(query, page=1):
    payload = client.graphql(
        queries.SEARCH,
        variables={'query': query, 'page': int(page)},
        operation_name='searchGloboplay',
        cache_seconds=600,
    )
    search_data = (payload.get('data') or {}).get('search') or {}
    titles_obj = search_data.get('titles') or {}
    videos_obj = search_data.get('videos') or {}

    resources = []
    for t in titles_obj.get('resources') or []:
        entry = dict(t)
        entry.setdefault('__typename', 'Title')
        resources.append(entry)
    for v in videos_obj.get('resources') or []:
        entry = dict(v)
        entry.setdefault('__typename', 'Video')
        resources.append(entry)

    items = _map_resources(resources)
    next_page = (
        titles_obj.get('nextPage')
        if titles_obj.get('hasNextPage') and titles_obj.get('nextPage')
        else (videos_obj.get('nextPage') if videos_obj.get('hasNextPage') and videos_obj.get('nextPage') else None)
    )
    if next_page:
        items.append(_next_page_item('search', {'q': query, 'page': next_page}, next_page))
    return items


def _map_resources(resources):
    items = []
    for res in resources or []:
        if not res:
            continue
        typename = res.get('__typename')
        if typename == 'Category':
            nav = res.get('navigation') or {}
            identifier = nav.get('identifier')
            if not identifier:
                continue
            bg = _clean_high_res_url(res.get('background')) or kodi.fanart_default()
            items.append(
                {
                    'action': 'page',
                    'params': {'id': identifier, 'type': 'CATEGORIES'},
                    'label': res.get('name') or identifier,
                    'art': {'thumb': bg, 'fanart': bg},
                }
            )
        elif (typename == 'Title' or res.get('titleId')) and res.get('titleId'):
            poster = (res.get('poster') or {}).get('web')
            cover = res.get('cover') or {}
            fanart = cover.get('landscape') or cover.get('web') or kodi.fanart_default()
            if res.get('originVideoId') and res.get('type') == 'MOVIE':
                items.append(
                    {
                        'is_playable': True,
                        'id': str(res['originVideoId']),
                        'label': res.get('headline') or res['titleId'],
                        'meta': {
                            'title': res.get('headline'),
                            'plot': res.get('description'),
                            'year': res.get('releaseYear'),
                            'genres': res.get('genresNames') or [],
                            'countries': res.get('countries') or [],
                            'directors': res.get('directorsNames') or [],
                            'cast': res.get('castNames') or [],
                            'mpaa': res.get('contentRating'),
                            'mediatype': 'movie',
                        },
                        'art': {'poster': poster, 'thumb': poster or fanart, 'fanart': fanart},
                    }
                )
            else:
                items.append(
                    {
                        'action': 'title',
                        'params': {'id': res['titleId']},
                        'label': res.get('headline') or res['titleId'],
                        'meta': {
                            'title': res.get('headline'),
                            'plot': res.get('description'),
                            'year': res.get('releaseYear'),
                            'genres': res.get('genresNames') or [],
                            'mpaa': res.get('contentRating'),
                            'mediatype': 'tvshow',
                        },
                        'art': {'poster': poster, 'thumb': poster or fanart, 'fanart': fanart},
                    }
                )
        elif (typename == 'Video' or res.get('id')) and res.get('id'):
            thumb = res.get('thumb') or kodi.fanart_default()
            title_name = (res.get('title') or {}).get('headline') or ''
            label = res.get('headline') or str(res['id'])
            if title_name and title_name not in label:
                label = f'{title_name} - {label}'
            items.append(
                {
                    'is_playable': True,
                    'id': str(res['id']),
                    'label': label,
                    'meta': {
                        'title': label,
                        'tvshowtitle': title_name,
                        'plot': res.get('description'),
                        'duration': int((res.get('duration') or 0) / 1000),
                        'mediatype': 'episode',
                    },
                    'art': {'thumb': thumb, 'fanart': thumb},
                }
            )
    return items


def _map_episodes(episodes, show_title, fanart, poster=None, season_number=None):
    items = []
    for ep in episodes or []:
        if not ep:
            continue
        video = ep.get('video') if isinstance(ep.get('video'), dict) else ep
        ep_id = video.get('id') or ep.get('id')
        if not ep_id:
            continue
        number = ep.get('number')
        ep_season = ep.get('seasonNumber') or season_number
        title = video.get('headline') or ep.get('headline') or kodi.lang(35432, ep_id)
        label = f'{number}. {title}' if number else title
        thumb = video.get('thumb') or fanart
        aired = (video.get('exhibitedAt') or '').split('T')[0] or None
        items.append(
            {
                'is_playable': True,
                'id': str(ep_id),
                'label': label,
                'meta': {
                    'title': title,
                    'tvshowtitle': show_title,
                    'plot': video.get('description') or ep.get('description'),
                    'duration': int((video.get('duration') or 0) / 1000),
                    'episode': number,
                    'season': ep_season,
                    'aired': aired,
                    'mediatype': 'episode',
                },
                'art': {'thumb': thumb, 'fanart': fanart, 'poster': poster},
            }
        )
    return items


def _next_page_item(action, params, next_page):
    return {
        'action': action,
        'params': params,
        'label': f'{kodi.lang(34136)} ({next_page})',
        'art': {'thumb': kodi.media('next.png'), 'fanart': kodi.fanart_default()},
        'properties': {'SpecialSort': 'bottom'},
    }
