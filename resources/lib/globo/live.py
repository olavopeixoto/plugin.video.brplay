
import concurrent.futures
import datetime
import time

from resources.lib import stations
from resources.lib.core import config, kodi
from resources.lib.globo import auth, client, events, queries

# The list of channels sometimes comes without what tells the name and the plan of some of them
LIST_ATTEMPTS = 3


def _brasilia_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))


def _format_local_time(timestamp):
    if not timestamp:
        return ''
    dt = datetime.datetime.fromtimestamp(int(timestamp), tz=datetime.timezone(datetime.timedelta(hours=-3)))
    return dt.strftime('%H:%M')


def _get_globo_live_id():
    if auth.is_subscribed():
        return config.GLOBO_LIVE_SUBSCRIBER_MEDIA_ID
    return config.GLOBO_LIVE_MEDIA_ID


def _dates(days):
    today = _brasilia_now()
    return [(today + datetime.timedelta(days=offset)).strftime('%Y-%m-%d') for offset in range(days)]


def _join_days(daily_broadcasts):
    """Merge the lists of broadcasts fetched for each day, adding the later entries to the first day."""
    merged = {}
    for day, broadcasts in enumerate(daily_broadcasts):
        for broadcast in broadcasts:
            key = (broadcast.get('mediaId'), (broadcast.get('channel') or {}).get('id'))
            entries = (broadcast.get('epgByDate') or {}).get('entries') or []
            if day == 0 and key not in merged:
                merged[key] = {**broadcast, 'epgByDate': {'entries': list(entries)}}
            elif day and key in merged:
                known = merged[key]['epgByDate']['entries']
                starts = {entry.get('startTime') for entry in known}
                known.extend(entry for entry in entries if entry.get('startTime') not in starts)
    return list(merged.values())


def _query_day(day, *args, **kwargs):
    """Run a schedule query; only the first day is essential."""
    try:
        return client.graphql(*args, **kwargs)
    except Exception as exc:
        if not day:
            raise
        kodi.log(f'Globo: schedule of {day} unavailable: {exc}')
        return {}


def _fetch_affiliate_channel(affiliate, days=1):
    name, code, lat, lon = affiliate
    media_id = _get_globo_live_id()

    daily = []
    for day, date_str in enumerate(_dates(days)):
        payload = _query_day(
            day,
            queries.EPG_BY_COORDINATES,
            variables={
                'date': date_str,
                'mediaId': str(media_id),
                'coordinates': {'lat': str(lat), 'long': str(lon)},
            },
            operation_name='Epg',
            cache_seconds=300,
        )
        broadcast = (payload.get('data') or {}).get('broadcast')
        daily.append([broadcast] if broadcast else [])
    broadcast = next(iter(_join_days(daily)), None)
    if not broadcast:
        return None

    return _build_channel_item(
        broadcast=broadcast,
        fallback_name=f'Globo {code}',
        lat=lat,
        lon=lon,
        affiliate_code=code,
        is_globo_affiliate=True,
    )


def _query_list(day, date, affiliate_code):
    for attempt in range(LIST_ATTEMPTS):
        payload = _query_day(
            day,
            queries.EPG_BROADCAST_LIST,
            variables={'date': date, 'affiliateCode': affiliate_code},
            operation_name='getEpgBroadcastList',
            cache_seconds=300,
            force_refresh=attempt > 0,
        )
        broadcasts = (payload.get('data') or {}).get('broadcasts') or []
        if all(broadcast.get('media') for broadcast in broadcasts):
            break
    return broadcasts


def _get_events(broadcasts, date):
    try:
        found = events.get_broadcasts({broadcast.get('mediaId') for broadcast in broadcasts}, date)
    except Exception as exc:
        kodi.log(f'Globo: live events unavailable: {type(exc).__name__}: {exc}')
        return []
    kodi.log(f'Globo: {len(found)} live event(s)')
    return found


def _fetch_broadcast_list(days=1, with_events=True):
    affiliates = stations.get_globo_affiliates()
    lat = affiliates[0][2] if affiliates else None
    lon = affiliates[0][3] if affiliates else None
    affiliate_code = affiliates[0][1] if affiliates else None

    daily = []
    for day, date_str in enumerate(_dates(days)):
        daily.append(_query_list(day, date_str, affiliate_code))
    if with_events and daily[0]:
        daily[0] = daily[0] + _get_events(daily[0], _dates(1)[0])
    items = []
    for broadcast in _join_days(daily):
        channel = broadcast.get('channel') or {}
        item = _build_channel_item(
            broadcast=broadcast,
            fallback_name=channel.get('name') or 'Canal Globo',
            lat=lat if broadcast.get('geofencing') else None,
            lon=lon if broadcast.get('geofencing') else None,
        )
        if item:
            item['_channel_id'] = str(channel.get('id') or '')
            items.append(item)
    return items


def _schedule(entries):
    """Return [start, end, title, description] for each program."""
    programs = []
    for entry in entries:
        title = ': '.join(part for part in (entry.get('name'), entry.get('metadata')) if part)
        if title and entry.get('startTime') and entry.get('endTime'):
            programs.append([int(entry['startTime']), int(entry['endTime']), title, entry.get('description') or ''])
    return programs


def _build_channel_item(broadcast, fallback_name, lat=None, lon=None, affiliate_code=None, is_globo_affiliate=False):
    media = broadcast.get('media') or {}
    channel = broadcast.get('channel') or {}
    media_id = broadcast.get('mediaId')
    if not media_id:
        return None

    entries = (broadcast.get('epgByDate') or {}).get('entries') or []
    now_ts = int(time.time())
    epg = {}
    next_epg = {}
    sorted_entries = sorted(entries, key=lambda e: int(e.get('startTime') or 0))
    for idx, entry in enumerate(sorted_entries):
        start_t = int(entry.get('startTime') or 0)
        end_t = int(entry.get('endTime') or 0)
        if start_t <= now_ts < end_t:
            epg = entry
            if idx + 1 < len(sorted_entries):
                next_epg = sorted_entries[idx + 1]
            break

    title_obj = epg.get('title') or {}

    base_name = channel.get('name') or fallback_name
    if is_globo_affiliate and affiliate_code:
        channel_name = f'{base_name} {affiliate_code}'
    else:
        channel_name = (media.get('headline') or base_name).replace('Agora no ', '').replace('Agora na ', '').strip()

    program_name = epg.get('name') or ''
    if epg.get('metadata'):
        program_name = f"{program_name}: {epg['metadata']}" if program_name else epg['metadata']
    if not program_name:
        headline_fallback = (media.get('title') or {}).get('headline') or ''
        if headline_fallback and headline_fallback.lower() != channel_name.lower():
            program_name = headline_fallback

    start_str = _format_local_time(epg.get('startTime'))
    end_str = _format_local_time(epg.get('endTime'))
    time_range = f'{start_str} - {end_str}' if start_str and end_str else ''
    show_time = kodi.setting_bool('show_epg_time', True)

    label_parts = [f'[B]{channel_name}[/B]']
    if program_name:
        label_parts.append(f' - [I]{program_name}[/I]')
    if show_time and time_range:
        label_parts.append(f' ({time_range})')
    label = ''.join(label_parts)

    description = epg.get('description') or ''
    plot_lines = []
    if time_range:
        plot_lines.append(f'[B]{time_range}[/B]  {program_name}'.strip())
    elif program_name:
        plot_lines.append(f'[B]{program_name}[/B]')
    if description:
        plot_lines.append(description)
    if next_epg.get('name'):
        next_start = _format_local_time(next_epg.get('startTime'))
        next_line = f"A seguir ({next_start}): {next_epg['name']}" if next_start else f"A seguir: {next_epg['name']}"
        plot_lines.append(next_line)
    plot = '\n'.join(plot_lines)

    logo = channel.get('logo')
    fanart = (title_obj.get('cover') or {}).get('landscape') or broadcast.get('imageOnAir') or kodi.fanart_default()
    poster = (title_obj.get('poster') or {}).get('web')
    if is_globo_affiliate and affiliate_code:
        thumb = config.SNAPSHOT_URL.format(transmission=f'globo-{affiliate_code.lower()}') + f'?t={now_ts}'
    else:
        thumb = media.get('liveThumbnail') or fanart

    tags = [t for t in ([time_range, kodi.lang(32004) if epg.get('liveBroadcast') else ''] + (epg.get('tags') or [])) if t]

    return {
        'id': str(media_id),
        'service_id': media.get('serviceId'),
        'affiliate_code': affiliate_code,
        'lat': lat,
        'lon': lon,
        'label': label,
        'channel_name': channel_name,
        'schedule': _schedule(sorted_entries),
        'meta': {
            'title': label,
            'tvshowtitle': program_name,
            'plot': plot,
            'tagline': time_range,
            'duration': int(epg.get('durationInMinutes') or 0) * 60,
            'year': title_obj.get('releaseYear'),
            'countries': title_obj.get('countries') or [],
            'genres': title_obj.get('genresNames') or [],
            'cast': title_obj.get('castNames') or [],
            'directors': title_obj.get('directorsNames') or [],
            'mpaa': epg.get('contentRating'),
            'tags': tags,
            'studio': auth.get_service_name(media.get('serviceId')),
            'mediatype': 'episode',
        },
        'art': {
            'icon': logo,
            'clearlogo': logo,
            'thumb': thumb,
            'fanart': fanart,
            'poster': poster,
        },
    }


def get_live_channels(days=1, with_events=True):
    """Fetch Globo affiliates + Canais Globo broadcasts in parallel and filter by entitlement.

    The events come and go, so the TV mode, which numbers the channels, leaves them out.
    """
    affiliates = stations.get_globo_affiliates()
    tenant = client.get_tenant()
    include_paid = kodi.setting_bool('enable_paid_channels', True)
    # They are the ones of the Brazilian catalogue
    with_events = with_events and tenant == config.Tenants.GLOBO_PLAY

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        futures = []
        if tenant == config.Tenants.GLOBO_PLAY:
            for aff in affiliates:
                futures.append(executor.submit(_fetch_affiliate_channel, aff, days))
        if include_paid or tenant != config.Tenants.GLOBO_PLAY:
            futures.append(executor.submit(_fetch_broadcast_list, days, with_events))

        for future in concurrent.futures.as_completed(futures):
            try:
                value = future.result()
                if isinstance(value, list):
                    results.extend(value)
                elif value:
                    results.append(value)
            except Exception as exc:
                kodi.log(f'Live fetch worker error: {exc}')

    # Drop broadcast channel 196 when a regional Globo affiliate was already fetched
    has_affiliate = any(item.get('affiliate_code') for item in results)
    if has_affiliate:
        results = [item for item in results if item.get('_channel_id') != '196']

    # Deduplicate by (id, affiliate_code)
    seen = set()
    unique = []
    for item in results:
        key = (item['id'], item.get('affiliate_code'))
        if key not in seen:
            seen.add(key)
            unique.append(item)

    if not kodi.setting_bool('ignore_channel_authorization', False) and auth.is_logged_in():
        service_ids = [str(ch.get('service_id')) for ch in unique if ch.get('service_id')]
        authorized = auth.get_authorized_services(service_ids)
        logged_only = str(config.CadunServices.LOGGED_ONLY)
        unique = [
            ch for ch in unique
            if not ch.get('service_id')
            or str(ch.get('service_id')) in authorized
            or str(ch.get('service_id')) == logged_only
        ]
    elif not auth.is_logged_in() and not kodi.setting_bool('ignore_channel_authorization', False):
        # Free mode: show Globo main affiliate(s) and unencrypted/free channels
        logged_only = str(config.CadunServices.LOGGED_ONLY)
        unique = [
            ch for ch in unique
            if ch.get('affiliate_code')
            or not ch.get('service_id')
            or str(ch.get('service_id')) == logged_only
        ]

    unique.sort(key=lambda c: c.get('label', '').lower())
    return unique
