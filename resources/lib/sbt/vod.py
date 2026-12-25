
import json
import re
from urllib.parse import quote, urlencode

from resources.lib.core import cache, config, http_client, kodi, streams
from resources.lib.globo import playback
from resources.lib.sbt import auth as sbt_auth
from resources.lib.sbt import progress as sbt_progress
from resources.lib.sbt import session as sbt_session

SBT_API_BASE = 'https://content-api-prod.maissbt.com.br'
SBT_STREAM_BASE = 'https://stream.maissbt.com'
SBT_ASSETS_BASE = 'https://assets.maissbt.com'
SBT_REFERER = 'https://mais.sbt.com.br/'
SBT_ORIGIN = 'https://mais.sbt.com.br'

DEFAULT_ACCOUNT_ID = '6415726697001'
DEFAULT_POLICY_KEY = (
    'BCpkADawqM3QTxxiLRlfyDETNOMHsL4081HzUTX1vkx-Pt4XyuO136EBoH2I0O7o4OS5ngh00V4d7LIllUZ0Er4LTngkUlEi'
    '0yFOCiKGSHv5bW_Tna_-SmAC6Zo181bl3eKhrujKHd1x3KNct5HemyKJNnkxErFayLqQEmmAu-EUSBZnLY1HNDRvBEc'
)

CATALOG_PAGE_ID = '652e5473a6f5470016eebdd6'
KIDS_PAGE_ID = '652e54b423eec60017271357'
DEFAULT_TOP10_ID = '1792160350618979742'
DEFAULT_TOP10_CALC_ID = '1785264247893055893'
DEFAULT_TOP10_KIDS_ID = '1785804256686582749'

DEFAULT_LOCALE = 'pt-BR'
DEFAULT_DICTIONARY_ID = '64fe7f1723eec6001967d050'
DEFAULT_MAIN_MENU_ENTRY_ID = '64fe7f25a6f54700181b0f60'

# Local fallback configuration (same defaults as the web client)
LOCAL_FALLBACK_CONFIG = {
    'defaultLocale': DEFAULT_LOCALE,
    'dictionary': DEFAULT_DICTIONARY_ID,
    'mainMenuEntryId': DEFAULT_MAIN_MENU_ENTRY_ID,
    'ovp': {
        'url': SBT_API_BASE,
        'accountId': DEFAULT_ACCOUNT_ID,
        'policyKey': {'web': DEFAULT_POLICY_KEY},
    },
    'cloudinary': {
        'imagesBaseUrl': SBT_ASSETS_BASE,
    },
    'sso': {
        'url': 'https://auth.sbt.com.br/api/',
        'xAuthToken': '',
    },
    'profileService': {
        'url': 'https://user-profile-api.maissbt.com/v1',
    },
    'calculatedCarousels': [
        {'name': 'top10', 'type': 'playlist', 'id': DEFAULT_TOP10_CALC_ID},
        {'name': 'top10-kids', 'type': 'playlist', 'id': DEFAULT_TOP10_KIDS_ID},
    ],
}

SELECTIVE_FALLBACK_KEYS = ('defaultLocale', 'dictionary', 'mainMenuEntryId')

# Requests shared by one call of the add-on; a failed one is not kept
_MEM_CACHE = {}

# Official full category playlists verified from +SBT CMS catalog entries
CATEGORY_PLAYLISTS = (
    ('1801659981324223583', 'Novelas'),
    ('1801661125844895531', 'Séries'),
    ('1801662842952074637', 'Programas'),
    ('1783365315339332018', 'Filmes'),
)

PAGE_SIZE = 100
SEARCH_LIMIT = 100


def _content_headers():
    return {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Accept': 'application/json',
        'Accept-Language': 'pt-BR',
        'X-App-Type': 'web',
        'Referer': SBT_REFERER,
        'Origin': SBT_ORIGIN,
    }


def _playback_headers(policy_key):
    return {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Accept': f'application/json;pk={policy_key}',
        'Accept-Language': 'pt-BR',
        'X-App-Type': 'web',
        'Referer': SBT_REFERER,
        'Origin': SBT_ORIGIN,
    }


def _cached(key_name, fetch_fn, ttl):
    if not key_name or not ttl or ttl <= 0:
        return fetch_fn()
    if key_name in _MEM_CACHE:
        return _MEM_CACHE[key_name]
    hashed = cache.make_key('sbt_vod', key_name)
    cached = cache.get(hashed, ttl)
    if cached is not None:
        _MEM_CACHE[key_name] = cached
        return cached
    try:
        value = fetch_fn()
    except Exception:
        _MEM_CACHE.pop(key_name, None)
        raise
    if value:
        _MEM_CACHE[key_name] = value
        cache.set_value(hashed, value)
    else:
        _MEM_CACHE.pop(key_name, None)
    return value


def _parse_calculated_carousels(raw_calc):
    """Parse calculatedCarousels whether it is a JSON string, list of dicts, or dict."""
    result = {}
    data = raw_calc
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            return result
    if isinstance(data, dict):
        for k, v in data.items():
            if v:
                result[str(k)] = str(v)
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get('name') and item.get('id'):
                result[str(item['name'])] = str(item['id'])
    return result


def _merge_config(local_cfg, remote_meta, remote_status=None, remote_assets=None):
    """Shallow-merge config following: v = { ...u, ...m, ...y, assets: f } + selective fallback."""
    base_u = dict(local_cfg) if isinstance(local_cfg, dict) else {}
    status_m = remote_status if isinstance(remote_status, dict) else {}
    meta_y = remote_meta if isinstance(remote_meta, dict) else dict(base_u)
    assets_f = remote_assets if isinstance(remote_assets, dict) else {}

    merged = {**base_u, **status_m, **meta_y, 'assets': assets_f}
    for key in SELECTIVE_FALLBACK_KEYS:
        if not merged.get(key) and base_u.get(key):
            merged[key] = base_u[key]
    return merged


def _get_metadata():
    """Fetch, merge, and cache +SBT public bootstrap metadata (remote-first with local fallback)."""
    def _fetch():
        try:
            resp = http_client.request(
                'GET',
                f'{SBT_API_BASE}/metadata?',
                headers=_content_headers(),
                timeout=10,
            )
            if resp.ok:
                data = resp.json()
                if isinstance(data, dict):
                    return data
        except Exception as exc:
            kodi.log(f'+SBT metadata fetch failed: {exc}')
        return None

    remote_meta = _cached('sbt_vod_metadata', _fetch, ttl=21600)
    meta = _merge_config(LOCAL_FALLBACK_CONFIG, remote_meta)

    ovp = meta.get('ovp') if isinstance(meta.get('ovp'), dict) else {}
    policy_obj = ovp.get('policyKey') if isinstance(ovp.get('policyKey'), dict) else {}
    calc = _parse_calculated_carousels(meta.get('calculatedCarousels'))
    cloudinary = meta.get('cloudinary') if isinstance(meta.get('cloudinary'), dict) else {}
    sso = meta.get('sso') if isinstance(meta.get('sso'), dict) else {}
    profile_svc = meta.get('profileService') if isinstance(meta.get('profileService'), dict) else {}

    return {
        'api_base': str(ovp.get('url') or SBT_API_BASE).rstrip('/'),
        'account_id': str(ovp.get('accountId') or DEFAULT_ACCOUNT_ID),
        'policy_key': str(policy_obj.get('web') or DEFAULT_POLICY_KEY),
        'images_base': str(cloudinary.get('imagesBaseUrl') or SBT_ASSETS_BASE).rstrip('/'),
        'top10_id': str(calc.get('top10') or DEFAULT_TOP10_CALC_ID),
        'top10_kids_id': str(calc.get('top10-kids') or DEFAULT_TOP10_KIDS_ID),
        'sso_url': str(sso.get('url') or 'https://auth.sbt.com.br/api/').rstrip('/'),
        'sso_auth_token': str(sso.get('xAuthToken') or ''),
        'profile_api_url': str(profile_svc.get('url') or 'https://user-profile-api.maissbt.com/v1').rstrip('/'),
        'default_locale': str(meta.get('defaultLocale') or DEFAULT_LOCALE),
        'dictionary_id': str(meta.get('dictionary') or DEFAULT_DICTIONARY_ID),
        'main_menu_entry_id': str(meta.get('mainMenuEntryId') or DEFAULT_MAIN_MENU_ENTRY_ID),
        'assets': meta.get('assets') or {},
    }


def _playback_get(path, params=None, cache_key=None, ttl=0):
    cfg = _get_metadata()
    url = f"{cfg['api_base']}{path}"
    if params:
        url = f'{url}?{urlencode(params)}'

    def _fetch():
        try:
            resp = http_client.request(
                'GET',
                url,
                headers=_playback_headers(cfg['policy_key']),
                timeout=12,
            )
            if resp.ok:
                return resp.json()
            kodi.log(f'+SBT playback HTTP {resp.status_code} for {url}')
        except Exception as exc:
            kodi.log(f'+SBT playback request failed for {url}: {exc}')
        return None

    return _cached(cache_key, _fetch, ttl=ttl)


def _content_get(path, params=None, cache_key=None, ttl=0):
    cfg = _get_metadata()
    url = f"{cfg['api_base']}{path}"
    if params:
        url = f'{url}?{urlencode(params)}'

    def _fetch():
        try:
            resp = http_client.request(
                'GET',
                url,
                headers=_content_headers(),
                timeout=12,
            )
            if resp.ok:
                return resp.json()
            kodi.log(f'+SBT content HTTP {resp.status_code} for {url}')
        except Exception as exc:
            kodi.log(f'+SBT content request failed for {url}: {exc}')
        return None

    return _cached(cache_key, _fetch, ttl=ttl)


def _resolve_image(path):
    if not path:
        return ''
    path = str(path).strip()
    if not path:
        return ''
    if path.startswith('http://') or path.startswith('https://'):
        return path
    if path.startswith('/'):
        return f'{SBT_STREAM_BASE}{path}'
    return f'{SBT_STREAM_BASE}/{path}'


def _is_generic_logo(url):
    return not url or 'maissbt-logo-' in str(url).lower()


def _build_art(video):
    cf = video.get('custom_fields') or {}
    vertical = _resolve_image(cf.get('vertical_card'))
    horizontal = _resolve_image(cf.get('horizontal_card'))
    hero = _resolve_image(cf.get('hero_image'))

    raw_poster = video.get('poster') or ''
    raw_thumb = video.get('thumbnail') or ''
    if _is_generic_logo(raw_poster):
        raw_poster = ''
    if _is_generic_logo(raw_thumb):
        raw_thumb = ''

    poster = vertical or raw_poster or horizontal or hero or kodi.icon_default()
    thumb = horizontal or raw_thumb or vertical or raw_poster or hero or kodi.icon_default()
    fanart = hero or horizontal or raw_poster or kodi.fanart_default()
    return {
        'poster': poster,
        'thumb': thumb,
        'icon': thumb,
        'fanart': fanart,
    }


def _is_placeholder_source(src_url, duration_ms=0):
    if not src_url:
        return True
    low = src_url.lower()
    if 'teste.sbt.com.br' in low:
        return True
    return '/main.mp4' in low and int(duration_ms or 0) <= 10000


def _has_real_playable_source(video):
    for src in video.get('sources') or []:
        src_url = src.get('src') or ''
        if src_url and not _is_placeholder_source(src_url, src.get('duration') or video.get('duration')):
            return True
    return False


def _widevine_license_url(source):
    """Return the Widevine license server the +SBT API lists for a source, or an empty string."""
    widevine = (source.get('key_systems') or {}).get(streams.WIDEVINE_KEY_SYSTEM) or {}
    return (widevine.get('license_url') or '').strip()


def _is_show_container(video):
    cf = video.get('custom_fields') or {}
    container = (cf.get('container') or '').strip().lower()
    if container == 'show':
        ep_count = int(video.get('episodeCount') or 0)
        if ep_count > 0:
            return True
        if not _has_real_playable_source(video):
            return True
    return container == 'season'


def _safe_int(value):
    try:
        if value is None or value == '':
            return None
        return int(str(value).strip())
    except (ValueError, TypeError):
        return None


def _build_meta(video, mediatype='tvshow'):
    cf = video.get('custom_fields') or {}
    name = (video.get('name') or '').strip() or str(video.get('id') or '')
    plot = (video.get('long_description') or video.get('description') or '').strip()
    meta = {
        'title': name,
        'plot': plot,
        'studio': '+SBT',
        'mediatype': mediatype,
    }
    year_str = str(cf.get('release_year') or '').strip()
    if year_str.isdigit():
        meta['year'] = int(year_str)
    genres = (cf.get('genres') or '').strip()
    if genres:
        meta['genres'] = [g.strip() for g in genres.split(',') if g.strip()]
    rating = (cf.get('parental_rating') or '').strip()
    if rating and rating != 'SEM_CLASSIFICACAO':
        meta['mpaa'] = rating
    duration_ms = int(video.get('duration') or 0)
    if duration_ms > 10000:
        meta['duration'] = duration_ms // 1000
    season_num = _safe_int(cf.get('season_order_number') or cf.get('season_number') or cf.get('season'))
    if season_num is not None:
        meta['season'] = season_num
    ep_num = _safe_int(cf.get('episode_order_number') or cf.get('episode_number') or cf.get('episode'))
    if ep_num is not None:
        meta['episode'] = ep_num
    return meta


def _video_to_item(video, force_playable=False):
    if not isinstance(video, dict):
        return None
    video_id = str(video.get('id') or '').strip()
    if not video_id:
        return None
    name = (video.get('name') or '').strip() or video_id
    cf = video.get('custom_fields') or {}
    container = (cf.get('container') or '').strip().lower()
    art = _build_art(video)

    if not force_playable and _is_show_container(video):
        if container == 'season':
            return {
                'action': 'sbt_season',
                'params': {'id': video_id, 'title': name},
                'label': name,
                'meta': _build_meta(video, mediatype='season'),
                'art': art,
            }
        ep_count = int(video.get('episodeCount') or 0)
        label = f'{name} ({ep_count})' if ep_count > 0 else name
        return {
            'action': 'sbt_title',
            'params': {'id': video_id, 'title': name},
            'label': label,
            'meta': _build_meta(video, mediatype='tvshow'),
            'art': art,
        }

    content_type = (cf.get('content_type') or '').strip().lower()
    mediatype = 'movie' if content_type == 'filme' else 'episode'
    return {
        'is_playable': True,
        'play_action': 'play_sbt_vod',
        'id': video_id,
        'label': name,
        'meta': _build_meta(video, mediatype=mediatype),
        'art': art,
    }


def _extract_playlist_id(query_path):
    if not query_path:
        return None
    match = re.search(r'/playlists/([^/?]+)', str(query_path))
    return match.group(1) if match else None


def _get_page_carousels(page_id, cache_prefix, is_kids=False, exclude_ids=None):
    """Load OVP carousel containers from a +SBT CMS page entry."""
    page_data = _content_get(
        f'/content/entry/{page_id}',
        params={'locale': 'pt-BR'},
        cache_key=f'sbt_page_{cache_prefix}_{page_id}',
        ttl=3600,
    )
    if not isinstance(page_data, dict):
        return []
    container_ids = page_data.get('containers') or []
    if not container_ids:
        return []

    ids_csv = ','.join(str(cid) for cid in container_ids if cid)
    entries_data = _content_get(
        '/content/entries',
        params={'id': ids_csv, 'offset': 0, 'size': 50, 'locale': 'pt-BR'},
        cache_key=f'sbt_entries_{cache_prefix}_{len(container_ids)}',
        ttl=3600,
    )
    if isinstance(entries_data, list):
        entries = entries_data
    elif isinstance(entries_data, dict):
        entries = entries_data.get('entries') or entries_data.get('items') or []
    else:
        entries = []

    by_id = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        meta_obj = entry.get('_meta') if isinstance(entry.get('_meta'), dict) else {}
        eid = str(meta_obj.get('id') or entry.get('id') or '')
        if eid:
            by_id[eid] = entry

    ordered = [by_id[str(cid)] for cid in container_ids if str(cid) in by_id]
    if not ordered:
        ordered = [e for e in entries if isinstance(e, dict)]

    items = []
    seen_playlists = set(exclude_ids or ())
    for entry in ordered:
        if (entry.get('type') or '').lower() != 'ovp':
            continue
        if bool(entry.get('showIfKids')) != bool(is_kids):
            continue
        template = str(entry.get('template') or '').lower()
        if 'hero-banner' in template:
            continue
        playlist_id = _extract_playlist_id(entry.get('query'))
        if not playlist_id or playlist_id in seen_playlists:
            continue
        seen_playlists.add(playlist_id)
        label = str(
            entry.get('displayText')
            or entry.get('title')
            or entry.get('name')
            or '+SBT'
        ).strip()
        items.append(
            {
                'action': 'sbt_playlist',
                'params': {'id': playlist_id, 'title': label},
                'label': label,
                'meta': {
                    'title': label,
                    'plot': kodi.lang(35388, label),
                    'studio': '+SBT',
                },
                'art': {
                    'thumb': kodi.media('ondemand.png'),
                    'icon': kodi.media('ondemand.png'),
                    'fanart': kodi.fanart_default(),
                },
            }
        )
    return items


def _get_account_items():
    """Menu entries of the account; the profile and its lists appear only while the login works."""
    state = sbt_session.check()
    sbt_auth.warn_if_login_expired(state)

    def entry(action, label, plot, icon):
        return {
            'action': action,
            'params': {},
            'label': label,
            'meta': {'plot': plot},
            'art': {'thumb': kodi.media(icon), 'fanart': kodi.fanart_default()},
        }

    status = entry(
        'sbt_account_status',
        kodi.lang(35376, sbt_auth.status_text(state)),
        kodi.lang(35380),
        'tools.png',
    )
    if state == sbt_session.OFFLINE:
        return [status]
    if state != sbt_session.CONNECTED:
        return [
            entry(
                'sbt_sign_in',
                kodi.lang(35243),
                f'{kodi.lang(35376, sbt_auth.status_text(state))}\n{kodi.lang(35381, sbt_auth.SIGN_IN_ADDRESS)}',
                'tools.png',
            )
        ]
    profile_name = sbt_auth.get_active_profile()['name']
    return [
        status,
        entry(
            'sbt_choose_profile',
            f'{kodi.lang(35245)} - {profile_name}' if profile_name else kodi.lang(35245),
            kodi.lang(35382),
            'tools.png',
        ),
        entry('sbt_continue_watching', kodi.lang(35098), kodi.lang(35383), 'ondemand.png'),
        entry('sbt_my_list', kodi.lang(35099), kodi.lang(35384), 'featured.png'),
    ]


def get_vod_root():
    """Build the +SBT On Demand root menu (profile, personal lists, search, categories, carousels)."""
    items = [
        {
            'action': 'sbt_live',
            'params': {},
            'label': kodi.lang(35213),
            'meta': {'plot': kodi.lang(35385)},
            'art': {'thumb': kodi.media('live.png'), 'fanart': kodi.fanart_default()},
        },
        *_get_account_items(),
        {
            'action': 'sbt_search',
            'params': {},
            'label': kodi.lang(35093),
            'meta': {'plot': kodi.lang(35386)},
            'art': {'thumb': kodi.media('search.png'), 'fanart': kodi.fanart_default()},
        },
        {
            'action': 'sbt_playlist',
            'params': {'id': DEFAULT_TOP10_ID, 'title': kodi.lang(35094)},
            'label': kodi.lang(35094),
            'meta': {'plot': kodi.lang(35387)},
            'art': {'thumb': kodi.media('featured.png'), 'fanart': kodi.fanart_default()},
        },
    ]

    exclude_ids = {DEFAULT_TOP10_ID}
    for pl_id, pl_label in CATEGORY_PLAYLISTS:
        exclude_ids.add(pl_id)
        items.append(
            {
                'action': 'sbt_playlist',
                'params': {'id': pl_id, 'title': pl_label},
                'label': pl_label,
                'meta': {'title': pl_label, 'plot': kodi.lang(35388, pl_label), 'studio': '+SBT'},
                'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
            }
        )

    items.append(
        {
            'action': 'sbt_kids',
            'params': {},
            'label': kodi.lang(35095),
            'meta': {'plot': kodi.lang(35389)},
            'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
        }
    )

    items.extend(_get_page_carousels(CATALOG_PAGE_ID, 'catalog', is_kids=False, exclude_ids=exclude_ids))
    return items


def get_kids_root():
    """Build the +SBT Kids catalog menu."""
    cfg = _get_metadata()
    title = f'{kodi.lang(35094)} Kids'
    items = [
        {
            'action': 'sbt_playlist',
            'params': {'id': cfg['top10_kids_id'], 'title': title},
            'label': title,
            'meta': {'plot': kodi.lang(35390)},
            'art': {'thumb': kodi.media('featured.png'), 'fanart': kodi.fanart_default()},
        },
    ]
    items.extend(_get_page_carousels(KIDS_PAGE_ID, 'kids', is_kids=True))
    return items


def get_continue_watching_items():
    """Build playable Kodi items from the active +SBT profile's Continue Watching list."""
    raw = sbt_auth.get_continue_watching()
    if raw is None:
        kodi.notify(sbt_auth.unavailable_message(), icon='WARNING', time_ms=6000)
        return []
    if not raw:
        return []

    items = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        ep_id = str(entry.get('episodeId') or entry.get('titleId') or '').strip()
        if not ep_id:
            continue
        title_name = (entry.get('titleName') or '').strip()
        ep_name = (entry.get('episodeName') or '').strip()
        label = title_name or ep_name or ep_id
        if title_name and ep_name and ep_name != title_name:
            label = f'{title_name} - {ep_name}'

        raw_stopped = _safe_int(entry.get('stoppedAt')) or 0
        raw_duration = _safe_int(entry.get('duration')) or 0
        # +SBT profile API returns stoppedAt and duration in milliseconds (e.g. 27000, 1260000)
        if raw_duration > 18000 or raw_stopped > 18000:
            duration = raw_duration // 1000
            stopped_at = raw_stopped // 1000
        else:
            duration = raw_duration
            stopped_at = raw_stopped
        plot_parts = []
        if duration > 0 and stopped_at > 0:
            rem = max(0, duration - stopped_at)
            mins, secs = divmod(rem, 60)
            hrs, mins = divmod(mins, 60)
            rem_str = f'{hrs}h {mins:02d}min' if hrs else f'{mins}min {secs:02d}s'
            plot_parts.append(f'Faltam {rem_str}')
        desc = (entry.get('shortDescriptionEpisode') or entry.get('shortDescriptionTitle') or '').strip()
        if desc:
            plot_parts.append(desc)

        card = _resolve_image(entry.get('cardImage'))
        bg = _resolve_image(entry.get('backgroundImage'))
        art = {
            'poster': card or bg or kodi.icon_default(),
            'thumb': card or bg or kodi.icon_default(),
            'icon': card or bg or kodi.icon_default(),
            'fanart': bg or card or kodi.fanart_default(),
        }
        meta = {
            'title': label,
            'tvshowtitle': title_name,
            'plot': ' — '.join(plot_parts),
            'studio': '+SBT',
            'mediatype': 'episode',
        }
        if duration > 0:
            meta['duration'] = duration
        can_resume = stopped_at > 5 and (not duration or stopped_at < (duration - 15))
        if can_resume and duration > 0:
            meta['resume_time'] = stopped_at
            meta['total_time'] = duration
        rating = (entry.get('parentalRating') or '').strip()
        if rating:
            meta['mpaa'] = rating

        items.append(
            {
                'is_playable': True,
                'play_action': 'play_sbt_vod',
                'id': ep_id,
                'resume': stopped_at if can_resume else 0,
                'total': duration,
                'label': label,
                'meta': meta,
                'art': art,
            }
        )
    return items


def get_my_list_items():
    """Build Kodi items from the active +SBT profile's My List."""
    raw = sbt_auth.get_my_list()
    if raw is None:
        kodi.notify(sbt_auth.unavailable_message(), icon='WARNING', time_ms=6000)
        return []
    if not raw:
        return []

    items = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        # Handle either Brightcove-like video objects or profile-service title records
        if entry.get('id') and entry.get('name'):
            item = _video_to_item(entry)
            if item:
                items.append(item)
            continue

        title_id = str(entry.get('titleId') or entry.get('episodeId') or entry.get('_id') or '').strip()
        if not title_id:
            continue
        title_name = (entry.get('titleName') or entry.get('episodeName') or entry.get('name') or title_id).strip()
        card = _resolve_image(entry.get('cardImage') or entry.get('verticalCard') or entry.get('poster'))
        bg = _resolve_image(entry.get('backgroundImage') or entry.get('heroImage'))
        art = {
            'poster': card or bg or kodi.icon_default(),
            'thumb': card or bg or kodi.icon_default(),
            'icon': card or bg or kodi.icon_default(),
            'fanart': bg or card or kodi.fanart_default(),
        }
        fmt = (entry.get('contentFormat') or '').strip().lower()
        if fmt == 'episode' or entry.get('episodeId'):
            items.append(
                {
                    'is_playable': True,
                    'play_action': 'play_sbt_vod',
                    'id': str(entry.get('episodeId') or title_id),
                    'label': title_name,
                    'meta': {
                        'title': title_name,
                        'plot': (entry.get('shortDescriptionEpisode') or entry.get('shortDescriptionTitle') or '').strip(),
                        'studio': '+SBT',
                        'mediatype': 'episode',
                    },
                    'art': art,
                }
            )
        else:
            items.append(
                {
                    'action': 'sbt_title',
                    'params': {'id': title_id, 'title': title_name},
                    'label': title_name,
                    'meta': {
                        'title': title_name,
                        'plot': (entry.get('shortDescriptionTitle') or '').strip(),
                        'studio': '+SBT',
                        'mediatype': 'tvshow',
                    },
                    'art': art,
                }
            )
    return items


def get_playlist(playlist_id, page=1):
    """List titles/videos inside a +SBT Brightcove playlist."""
    cfg = _get_metadata()
    account_id = cfg['account_id']
    page = max(1, int(page or 1))
    cache_key = f'sbt_pl_v2_{playlist_id}'

    def _fetch_playlist():
        # Match exact browser request params first, then retry without query params
        for params in ({'limit': 999999, 'offset': 0}, None):
            data = _playback_get(
                f'/playback/v1/accounts/{account_id}/playlists/{playlist_id}',
                params=params,
            )
            if isinstance(data, dict) and data.get('videos'):
                kodi.log(f"+SBT playlist {playlist_id}: {len(data['videos'])} videos (params={params})")
                return data['videos']
        if playlist_id == DEFAULT_TOP10_ID:
            alt = _playback_get(
                f"/playback/v1/accounts/{account_id}/playlists/{cfg['top10_id']}",
                params={'limit': 999999, 'offset': 0},
            )
            if isinstance(alt, dict) and alt.get('videos'):
                return alt['videos']
        kodi.log(f'+SBT playlist {playlist_id}: returned 0 videos')
        return []

    videos = _cached(cache_key, _fetch_playlist, ttl=1800) or []
    start = (page - 1) * PAGE_SIZE
    chunk = videos[start:start + PAGE_SIZE]

    items = []
    for video in chunk:
        item = _video_to_item(video)
        if item:
            items.append(item)

    if len(videos) > start + PAGE_SIZE:
        items.append(
            {
                'action': 'sbt_playlist',
                'params': {'id': playlist_id, 'page': page + 1},
                'label': kodi.lang(34136),
                'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
            }
        )
    return items


def _extract_videos_from_payload(data):
    if isinstance(data, list):
        return [v for v in data if isinstance(v, dict)]
    if isinstance(data, dict):
        for key in ('videos', 'episodes', 'seasons', 'items', 'data', 'children'):
            val = data.get(key)
            if isinstance(val, list) and val:
                return [v for v in val if isinstance(v, dict)]
    return []


def _query_children(parent_id, page=1, parent_obj=None):
    """Discover child seasons or episodes linked to a Show or Season ID."""
    cfg = _get_metadata()
    account_id = cfg['account_id']
    page = max(1, int(page or 1))
    offset = (page - 1) * PAGE_SIZE
    parent_id_str = str(parent_id or '').strip()

    # 1. Verified +SBT Brightcove custom fields: season_reference_id & show_reference_id
    primary_queries = (
        f'season_reference_id:{parent_id_str}',
        f'show_reference_id:{parent_id_str}',
        f'+season_reference_id:"{parent_id_str}"',
        f'+show_reference_id:"{parent_id_str}"',
    )
    for base_path in (
        f'/playback/v1/accounts/{account_id}/videos',
        f'/v1/accounts/{account_id}/videos',
    ):
        for q in primary_queries:
            data = _playback_get(
                base_path,
                params={'q': q, 'limit': PAGE_SIZE, 'offset': offset},
            )
            vids = _extract_videos_from_payload(data)
            filtered = [v for v in vids if str(v.get('id') or '') != parent_id_str]
            if filtered:
                kodi.log(f'+SBT children({parent_id_str}): {len(filtered)} via {base_path}?q={q}')
                return filtered

    # 2. Check if parent_obj itself already embeds seasons/episodes/children
    if isinstance(parent_obj, dict):
        embedded = _extract_videos_from_payload(parent_obj)
        filtered = [v for v in embedded if str(v.get('id') or '') != parent_id_str]
        if filtered:
            kodi.log(f'+SBT children({parent_id_str}): {len(filtered)} embedded in parent_obj')
            return filtered

    # 3. Fallback: playlist by parent_id / reference_id
    if page == 1:
        pl_candidates = [parent_id_str]
        ref_id = str((parent_obj or {}).get('reference_id') or '').strip()
        if ref_id and ref_id not in pl_candidates:
            pl_candidates.append(ref_id)
        for pl_id in pl_candidates:
            data = _playback_get(
                f'/playback/v1/accounts/{account_id}/playlists/{pl_id}',
                params={'limit': 999999, 'offset': 0},
            )
            vids = _extract_videos_from_payload(data)
            filtered = [v for v in vids if str(v.get('id') or '') != parent_id_str]
            if filtered:
                kodi.log(f'+SBT children({parent_id_str}): {len(filtered)} via playlists/{pl_id}')
                return filtered

    # 4. Last-resort fallback: search by show name and keep matching episodes/seasons
    show_name = str((parent_obj or {}).get('name') or '').strip()
    if show_name and page == 1:
        data = _playback_get(
            f'/playback/v1/accounts/{account_id}/videos',
            params={'q': show_name, 'limit': PAGE_SIZE, 'offset': 0},
        )
        vids = _extract_videos_from_payload(data)
        name_low = show_name.casefold()
        matched = []
        for v in vids:
            if str(v.get('id') or '') == parent_id_str:
                continue
            cf = v.get('custom_fields') or {}
            container = (cf.get('container') or '').strip().lower()
            if container == 'show':
                continue
            cf_blob = ' '.join(str(val) for val in cf.values() if val).casefold()
            if parent_id_str.casefold() in cf_blob or name_low in cf_blob or name_low in (v.get('name') or '').casefold():
                matched.append(v)
        if matched:
            kodi.log(f'+SBT children({parent_id_str}): {len(matched)} via name fallback ({show_name})')
            return matched

    kodi.log(f'+SBT children({parent_id_str}): 0 results')
    return []


def _sort_episodes(videos):
    def _key(v):
        cf = v.get('custom_fields') or {}
        s_num = _safe_int(cf.get('season_order_number') or cf.get('season_number') or cf.get('season'))
        e_num = _safe_int(cf.get('episode_order_number') or cf.get('episode_number') or cf.get('episode'))
        name = (v.get('name') or '').strip()
        if e_num is None:
            m = re.search(r'(?:cap[íi]tulo|epis[óo]dio|ep\.?)\s*(\d+)', name, re.IGNORECASE)
            if m:
                e_num = int(m.group(1))
        return (
            s_num if s_num is not None else 9999,
            e_num if e_num is not None else 99999,
            name.casefold(),
        )

    return sorted(videos, key=_key)


def _extract_list_payload(data, keys=('seasons', 'episodes', 'videos', 'items', 'data', 'results')):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in keys:
            val = data.get(key)
            if isinstance(val, list):
                return val
    return []


def _get_show_seasons(show_id):
    """Fetch seasons (and possibly embedded episodes) from official /show/{id}/seasons."""
    show_id_str = str(show_id or '').strip()
    if not show_id_str:
        return []
    path = f'/show/{show_id_str}/seasons'
    data = _content_get(path, cache_key=f'sbt_show_seasons_{show_id_str}', ttl=900)
    if data is None:
        data = _playback_get(path, cache_key=f'sbt_show_seasons_pb_{show_id_str}', ttl=900)
    seasons = _extract_list_payload(data, keys=('seasons', 'data', 'items', 'videos', 'results'))
    if isinstance(data, dict) and not seasons and any(data.get(key) for key in ('id', 'seasonId', 'episodes', 'videos')):
        seasons = [data]
    kodi.log(f'+SBT /show/{show_id_str}/seasons -> {len(seasons)} season(s)')
    return seasons


def _normalize_episode_dict(ep, fallback_art=None):
    if not isinstance(ep, dict):
        return None
    ep_id = str(ep.get('id') or ep.get('episodeId') or ep.get('videoId') or ep.get('_id') or '').strip()
    if not ep_id:
        return None
    normalized = dict(ep)
    normalized['id'] = ep_id
    if not normalized.get('name'):
        normalized['name'] = (
            ep.get('title')
            or ep.get('episodeName')
            or ep.get('displayName')
            or ep_id
        )
    if not normalized.get('description') and ep.get('synopsis'):
        normalized['description'] = ep.get('synopsis')
    if not normalized.get('poster'):
        img = ep.get('cardImage') or ep.get('thumbnail') or ep.get('image') or ep.get('cover')
        if img:
            normalized['poster'] = _resolve_image(img)
    if not normalized.get('thumbnail') and normalized.get('poster'):
        normalized['thumbnail'] = normalized['poster']
    cf = dict(ep.get('custom_fields') or {})
    if 'episode_order_number' not in cf:
        for k in ('episodeNumber', 'episode_number', 'order', 'number'):
            if ep.get(k) is not None:
                cf['episode_order_number'] = ep.get(k)
                break
    if 'season_order_number' not in cf:
        for k in ('seasonNumber', 'season_number'):
            if ep.get(k) is not None:
                cf['season_order_number'] = ep.get(k)
                break
    if cf:
        normalized['custom_fields'] = cf
    item = _video_to_item(normalized, force_playable=True)
    if item and fallback_art:
        art = item.get('art') or {}
        for k, v in fallback_art.items():
            if not art.get(k) and v:
                art[k] = v
        item['art'] = art
    return item


def _extract_season_episodes(season_obj):
    if not isinstance(season_obj, dict):
        return []
    for key in ('episodes', 'videos', 'items', 'chapters', 'data'):
        val = season_obj.get(key)
        if isinstance(val, list) and val:
            return val
    return []


def _season_identifier(season_obj, idx=1):
    for key in ('id', 'seasonId', 'playlistId', '_id', 'reference_id'):
        val = str(season_obj.get(key) or '').strip()
        if val:
            return val
    return f'idx_{idx}'


def _season_to_item(season_obj, show_id, idx=1, fallback_art=None):
    season_id = _season_identifier(season_obj, idx=idx)
    num = _safe_int(
        season_obj.get('seasonNumber')
        or season_obj.get('number')
        or season_obj.get('order')
        or (season_obj.get('custom_fields') or {}).get('season_order_number')
    )
    name = (
        season_obj.get('name')
        or season_obj.get('title')
        or season_obj.get('seasonName')
        or (f'Temporada {num}' if num is not None else f'Temporada {idx}')
    )
    name = str(name).strip()
    embedded = _extract_season_episodes(season_obj)
    ep_count = _safe_int(season_obj.get('episodeCount') or season_obj.get('episodesCount')) or len(embedded)
    label = f'{name} ({ep_count})' if ep_count else name

    art = _build_art(season_obj) if isinstance(season_obj, dict) else {}
    if fallback_art:
        for k, v in fallback_art.items():
            if not art.get(k) and v:
                art[k] = v

    meta = {
        'title': name,
        'plot': (season_obj.get('long_description') or season_obj.get('description') or season_obj.get('synopsis') or '').strip(),
        'studio': '+SBT',
        'mediatype': 'season',
    }
    if num is not None:
        meta['season'] = num

    return {
        'action': 'sbt_season',
        'params': {'id': season_id, 'show_id': str(show_id or ''), 'title': name},
        'label': label,
        'meta': meta,
        'art': art,
    }


def _fetch_season_episodes_by_id(season_id, show_id=''):
    """Fetch episodes for a season via /season/{id}/episodes, /show/{show}/seasons/{id}, or Brightcove playlist."""
    cfg = _get_metadata()
    account_id = cfg['account_id']
    sid = str(season_id or '').strip()
    shid = str(show_id or '').strip()
    if not sid:
        return []

    candidate_paths = []
    if shid:
        candidate_paths.append(f'/show/{shid}/seasons/{sid}/episodes')
        candidate_paths.append(f'/show/{shid}/season/{sid}/episodes')
    candidate_paths.extend([
        f'/season/{sid}/episodes',
        f'/seasons/{sid}/episodes',
    ])

    for path in candidate_paths:
        data = _content_get(path, cache_key=f'sbt_season_ep_{path}', ttl=900)
        eps = _extract_list_payload(data, keys=('episodes', 'videos', 'items', 'data', 'results'))
        if eps:
            kodi.log(f'+SBT season episodes({sid}): {len(eps)} via {path}')
            return eps

    for pl_path in (
        f'/playback/v1/accounts/{account_id}/playlists/{sid}',
        f'/playback/v1/accounts/{account_id}/playlists/ref:{sid}',
    ):
        data = _playback_get(
            pl_path,
            params={'limit': 999999, 'offset': 0},
            cache_key=f'sbt_season_pl_{pl_path}',
            ttl=900,
        )
        eps = _extract_list_payload(data, keys=('videos', 'episodes', 'items', 'data'))
        if eps:
            kodi.log(f'+SBT season episodes({sid}): {len(eps)} via {pl_path}')
            return eps

    return []


def get_title(title_id, page=1):
    """Open a +SBT Show/Title: list seasons, episodes, or play directly if it's a movie."""
    cfg = _get_metadata()
    account_id = cfg['account_id']

    title_obj = _playback_get(
        f'/playback/v1/accounts/{account_id}/videos/{title_id}',
        cache_key=f'sbt_video_meta_{title_id}',
        ttl=900,
    ) or {}
    fallback_art = _build_art(title_obj) if title_obj else {}

    # 1. Official +SBT show seasons endpoint: GET /show/{show_id}/seasons
    seasons_data = _get_show_seasons(title_id)
    if seasons_data:
        if len(seasons_data) > 1:
            return [
                _season_to_item(s, show_id=title_id, idx=idx, fallback_art=fallback_art)
                for idx, s in enumerate(seasons_data, start=1)
                if isinstance(s, dict)
            ]

        single = seasons_data[0]
        embedded = _extract_season_episodes(single)
        if embedded:
            sorted_eps = _sort_episodes([e for e in embedded if isinstance(e, dict)])
            items = [it for it in (_normalize_episode_dict(ep, fallback_art=fallback_art) for ep in sorted_eps) if it]
            if items:
                return items

        season_id = _season_identifier(single, idx=1)
        if season_id and not season_id.startswith('idx_'):
            items = get_season_episodes(season_id, page=1, show_id=title_id)
            if items:
                return items

    # 2. Direct playable title (e.g. movie)
    if title_obj and _has_real_playable_source(title_obj):
        item = _video_to_item(title_obj, force_playable=True)
        return [item] if item else []

    # 3. Fallback to Brightcove children query
    children = _query_children(title_id, page=page, parent_obj=title_obj)
    seasons = []
    episodes = []
    for child in children:
        cf = child.get('custom_fields') or {}
        container = (cf.get('container') or '').strip().lower()
        if container == 'season':
            seasons.append(child)
        elif container != 'show':
            episodes.append(child)

    if len(seasons) > 1:
        seasons_sorted = _sort_episodes(seasons)
        return [it for it in (_video_to_item(s) for s in seasons_sorted) if it]

    if len(seasons) == 1 and not episodes:
        season_id = str(seasons[0].get('id') or '')
        if season_id:
            return get_season_episodes(season_id, page=1, show_id=title_id)

    target_list = _sort_episodes(episodes or children)
    items = [it for it in (_video_to_item(ep, force_playable=True) for ep in target_list) if it]

    if len(children) >= PAGE_SIZE:
        items.append(
            {
                'action': 'sbt_title',
                'params': {'id': title_id, 'page': int(page) + 1},
                'label': kodi.lang(34136),
                'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
            }
        )
    return items


def get_season_episodes(season_id, page=1, show_id=''):
    """List playable episodes inside a +SBT Season."""
    cfg = _get_metadata()
    fallback_art = {}

    if show_id:
        title_obj = _playback_get(
            f"/playback/v1/accounts/{cfg['account_id']}/videos/{show_id}",
            cache_key=f'sbt_video_meta_{show_id}',
            ttl=900,
        ) or {}
        if title_obj:
            fallback_art = _build_art(title_obj)

        seasons_data = _get_show_seasons(show_id)
        for idx, s in enumerate(seasons_data, start=1):
            if not isinstance(s, dict):
                continue
            candidates = {
                str(s.get(k) or '').strip()
                for k in ('id', 'seasonId', 'playlistId', '_id', 'reference_id')
                if s.get(k)
            }
            candidates.add(f'idx_{idx}')
            if str(season_id) in candidates:
                embedded = _extract_season_episodes(s)
                if embedded:
                    sorted_eps = _sort_episodes([e for e in embedded if isinstance(e, dict)])
                    items = [
                        it for it in (_normalize_episode_dict(ep, fallback_art=fallback_art) for ep in sorted_eps)
                        if it
                    ]
                    if items:
                        return items
                break

    fetched = _fetch_season_episodes_by_id(season_id, show_id=show_id)
    if fetched:
        sorted_eps = _sort_episodes([e for e in fetched if isinstance(e, dict)])
        items = [it for it in (_normalize_episode_dict(ep, fallback_art=fallback_art) for ep in sorted_eps) if it]
        if items:
            return items

    season_obj = _playback_get(
        f"/playback/v1/accounts/{cfg['account_id']}/videos/{season_id}",
        cache_key=f'sbt_video_meta_{season_id}',
        ttl=900,
    ) or {}
    children = _query_children(season_id, page=page, parent_obj=season_obj)
    episodes = _sort_episodes(
        [
            c for c in children
            if (c.get('custom_fields') or {}).get('container', '').strip().lower() not in ('show', 'season')
        ]
        or children
    )
    items = [it for it in (_video_to_item(ep, force_playable=True) for ep in episodes) if it]
    if len(children) >= PAGE_SIZE:
        items.append(
            {
                'action': 'sbt_season',
                'params': {'id': season_id, 'show_id': show_id, 'page': int(page) + 1},
                'label': kodi.lang(34136),
                'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
            }
        )
    return items


def search(query):
    """Search the +SBT catalog the way its site does; shows come before single videos."""
    # The service ignores the offsets and always answers with everything it found
    params = {'q': query, 'showOffset': 0, 'videoOffset': 0, 'limit': SEARCH_LIMIT}
    data = _content_get('/videos/search', params=params) or {}
    items = [_video_to_item(video) for video in (data.get('shows') or []) + (data.get('videos') or [])]
    return sorted(filter(None, items), key=lambda item: item.get('action') != 'sbt_title')


def _select_best_source(video):
    """Pick the best DASH, HLS, or MP4 playable source from a Brightcove video response."""
    sources = video.get('sources') or []
    duration_ms = int(video.get('duration') or 0)
    prefer_dash = kodi.setting_bool('prefer_dash', False)

    dash_sources = []
    hls_sources = []
    mp4_sources = []

    for src in sources:
        src_url = (src.get('src') or '').strip()
        if not src_url or _is_placeholder_source(src_url, src.get('duration') or duration_ms):
            continue
        mime = (src.get('type') or '').lower()
        container = (src.get('container') or '').upper()
        if 'dash' in mime or '.mpd' in src_url.lower():
            dash_sources.append(src)
        elif 'mpegurl' in mime or '.m3u8' in src_url.lower():
            hls_sources.append(src)
        elif container == 'MP4' or '.mp4' in src_url.lower():
            mp4_sources.append(src)

    def _prefer_https(pool):
        https = [s for s in pool if (s.get('src') or '').startswith('https://')]
        return https[0] if https else (pool[0] if pool else None)

    dash_best = _prefer_https(dash_sources)
    hls_best = _prefer_https(hls_sources)
    mp4_best = _prefer_https(mp4_sources)

    if dash_best and (prefer_dash or not hls_best or _widevine_license_url(dash_best)):
        return dash_best, 'mpd', 'application/dash+xml'
    if hls_best:
        return hls_best, 'hls', 'application/vnd.apple.mpegurl'
    if dash_best:
        return dash_best, 'mpd', 'application/dash+xml'
    if mp4_best:
        return mp4_best, 'mp4', 'video/mp4'
    return None, None, None


def play_video(video_id, title='', resume=0, total=0):
    """Resolve a fresh signed stream URL and play it in Kodi, with Widevine when the video requires it."""
    cfg = _get_metadata()
    video = _playback_get(f"/playback/v1/accounts/{cfg['account_id']}/videos/{video_id}")
    if not video:
        kodi.notify(kodi.lang(35321, '+SBT'), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item(title or '+SBT'), succeeded=False)
        return

    selected, protocol, mime_type = _select_best_source(video)
    if not selected or not selected.get('src'):
        kodi.notify(kodi.lang(35322, '+SBT'), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item(title or video.get('name') or '+SBT'), succeeded=False)
        return

    license_url = _widevine_license_url(selected) if protocol == 'mpd' else ''
    if selected.get('key_systems') and not license_url:
        kodi.log(f'+SBT VOD {video_id}: unsupported DRM')
        kodi.resolve_url(kodi.create_list_item(video.get('name') or '+SBT'), succeeded=False)
        kodi.ok_dialog('+SBT', kodi.lang(35327, video.get('name') or title or '+SBT'))
        return

    if license_url and not streams.is_widevine_ready('+SBT'):
        kodi.resolve_url(kodi.create_list_item(title or video.get('name') or '+SBT'), succeeded=False)
        return

    stream_url = selected['src']
    resolved_title = title or (video.get('name') or '+SBT')
    art = _build_art(video)
    meta = _build_meta(video, mediatype='episode')
    resume_sec = int(resume or 0)
    total_sec = int(total or meta.get('duration') or 0)
    if total_sec > 18000 or resume_sec > 18000:
        resume_sec = resume_sec // 1000
        if total_sec > 18000:
            total_sec = total_sec // 1000
    if not total_sec and meta.get('duration'):
        total_sec = int(meta['duration'])
    valid_resume = resume_sec > 5 and (not total_sec or resume_sec < (total_sec - 15))
    if valid_resume:
        meta['resume_time'] = resume_sec
        if total_sec > 0:
            meta['total_time'] = total_sec

    item = kodi.create_list_item(
        label=resolved_title,
        meta=meta,
        art=art,
        is_playable=True,
    )
    if valid_resume:
        item.setProperty('StartOffset', str(resume_sec))
    item.setPath(stream_url)
    item.setContentLookup(False)
    if mime_type:
        item.setMimeType(mime_type)

    subtitles = []
    for track in video.get('text_tracks') or []:
        t_src = (track.get('src') or '').strip()
        if t_src and (track.get('kind') in ('captions', 'subtitles', None, '')):
            subtitles.append(t_src)
    if subtitles:
        item.setSubtitles(subtitles)

    header_parts = [
        f'User-Agent={quote(config.DEFAULT_USER_AGENT, safe="")}',
        f'Referer={quote(SBT_REFERER, safe="")}',
        f'Origin={quote(SBT_ORIGIN, safe="")}',
    ]
    encoded_headers = '&'.join(header_parts)

    if protocol in ('mpd', 'hls') and kodi.is_inputstream_available():
        item.setProperty('inputstream', 'inputstream.adaptive')
        item.setProperty('inputstream.adaptive.stream_headers', encoded_headers)
        item.setProperty('inputstream.adaptive.manifest_headers', encoded_headers)
        playback.apply_fixed_quality(item)
        if license_url:
            streams.apply_widevine(item, license_url, encoded_headers)
    elif protocol == 'mp4':
        item.setPath(f'{stream_url}|{encoded_headers}')

    kodi.log(f'+SBT VOD: playing {video_id} ({protocol}, drm={bool(license_url)})')
    kodi.resolve_url(item, succeeded=True)

    show_id = (video.get('custom_fields') or {}).get('show_reference_id')
    sbt_progress.track(
        video,
        stream_url,
        lambda: _playback_get(f"/playback/v1/accounts/{cfg['account_id']}/videos/{show_id}") if show_id else None,
    )
