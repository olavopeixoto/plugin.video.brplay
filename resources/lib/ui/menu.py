
import xbmcplugin

from resources.lib import my_channels
from resources.lib.core import kodi


def _playback_seconds(value):
    try:
        return max(0, int(float(value)))
    except (TypeError, ValueError, OverflowError):
        return 0


def render_items(items, content=None, category=None, sort_methods=None, cache_to_disc=True):
    """Render directory items using InfoTagVideo and short plugin URLs."""
    channel_options = None
    for entry in items or []:
        is_playable = bool(entry.get('is_playable', False))
        label = entry.get('label', '')
        meta = entry.get('meta') or {}
        art = entry.get('art') or {}
        properties = entry.get('properties') or {}

        list_item = kodi.create_list_item(
            label=label,
            meta=meta,
            art=art,
            is_playable=is_playable,
            properties=properties,
        )

        context_menu = []
        # HBO Max shows events, which end, as live
        if is_playable and entry.get('live') and entry.get('play_action') != 'play_hbo':
            channel_options = channel_options or my_channels.context_menu()
            context_menu += channel_options(entry)
        context_menu += [
            (kodi.lang(32072), f"RunPlugin({kodi.build_url('refresh')})"),
            (kodi.lang(33501), f"RunPlugin({kodi.build_url('clear_cache')})"),
        ]
        list_item.addContextMenuItems(context_menu)

        if is_playable:
            play_params = {
                'id': entry['id'],
                'live': '1' if entry.get('live') else '0',
            }
            if entry.get('lat') and entry.get('lon'):
                play_params['lat'] = entry['lat']
                play_params['lon'] = entry['lon']
            for key in ('resume', 'total'):
                seconds = _playback_seconds(entry.get(key))
                if seconds:
                    play_params[key] = seconds
            # Pass clean EPG/program title so Kodi's OSD shows it instead of generic "Agora na Globo"
            raw_title = (meta.get('title') or label or '').strip()
            if entry.get('live') and meta.get('tvshowtitle'):
                raw_title = meta['tvshowtitle'].strip()
            clean_title = (
                raw_title.replace('[B]', '')
                .replace('[/B]', '')
                .replace('[I]', '')
                .replace('[/I]', '')
                .strip()
            )
            if clean_title:
                play_params['title'] = clean_title[:120]
            play_action = entry.get('play_action') or 'play'
            url = kodi.build_url(play_action, **play_params)
            kodi.add_directory_item(url=url, list_item=list_item, is_folder=False)
        else:
            url = kodi.build_url(entry['action'], **(entry.get('params') or {}))
            kodi.add_directory_item(url=url, list_item=list_item, is_folder=True)

    kodi.end_directory(
        succeeded=True,
        content=content,
        category=category,
        sort_methods=sort_methods,
        cache_to_disc=cache_to_disc,
    )


def _has_any_open_channel_enabled():
    return any(
        kodi.setting_bool(key, True)
        for key in (
            'enable_cultura',
            'enable_sbt',
            'enable_band',
            'enable_record',
            'enable_gazeta',
            'enable_cnn',
            'enable_others',
        )
    )


def render_root():
    separate_open = kodi.setting_bool('separate_open_channels', False)
    # Live first, then one entry for each service, then what serves all of them
    entries = [('live', 35065 if separate_open else 32001, 'live.png')]
    if separate_open and _has_any_open_channel_enabled():
        entries.append(('open_live', 35066, 'live.png'))
    if kodi.setting_bool('enable_radios', True):
        entries.append(('radios', 35471, 'live.png'))
    if my_channels.has_any():
        entries.append(('my_channels', 35291, 'favorites.png'))
    entries.append(('vod', 31100, 'globoplay.png'))
    if kodi.setting_bool('enable_sbt', True):
        entries.append(('sbt_vod', 35072, 'ondemand.png'))
    if kodi.setting_bool('enable_band', True):
        entries.append(('band_videos', 35206, 'ondemand.png'))
    if kodi.setting_bool('enable_pluto', True):
        entries.append(('pluto', 35212, 'live.png'))
    if kodi.setting_bool('enable_hbo', False):
        entries.append(('hbo', 35283, 'ondemand.png'))
    entries += [('search_all', 32010, 'search.png'), ('open_settings', 32005, 'tools.png')]
    _render_menu(entries, category=kodi.addon_info('name'), cache_to_disc=False)


def _render_menu(entries, **options):
    render_items(
        [
            {
                'action': action,
                'params': {},
                'label': kodi.lang(label),
                'art': {'thumb': kodi.media(icon), 'fanart': kodi.fanart_default()},
            }
            for action, label, icon in entries
        ],
        **options,
    )


def render_pluto():
    from resources.lib.pluto import countries
    entries = [('pluto_live', 35213, 'live.png')]
    if countries.enabled():
        entries.append(('pluto_countries', 35290, 'live.png'))
    if kodi.setting_bool('pluto_vod', True):
        entries.append(('pluto_vod', 35256, 'ondemand.png'))
    entries += [('pluto_search', 35215, 'search.png'), ('pluto_choose_groups', 35254, 'tools.png')]
    _render_menu(entries, category=kodi.lang(35212), cache_to_disc=False)


def render_live(channels, category=None):
    entries = []
    for ch in channels or []:
        entries.append(
            {
                'is_playable': True,
                'play_action': ch.get('play_action') or 'play',
                'live': True,
                'id': ch['id'],
                'lat': ch.get('lat'),
                'lon': ch.get('lon'),
                'label': ch['label'],
                'meta': ch.get('meta'),
                'art': ch.get('art'),
                'can_move': ch.get('can_move'),
            }
        )
    render_items(
        entries,
        content='episodes',
        category=category or kodi.lang(32001),
        # The only method offered, so a sort order saved by Kodi cannot mix Globo with the other channels
        sort_methods=(xbmcplugin.SORT_METHOD_UNSORTED,),
        cache_to_disc=False,
    )
