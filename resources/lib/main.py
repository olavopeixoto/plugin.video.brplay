
import importlib

from resources.lib import channels
from resources.lib.core import cache, kodi
from resources.lib.globo import playback, vod
from resources.lib.ui import menu

# Live channels of a single provider: module and title
PROVIDER_LIVE = {
    'cultura_live': ('resources.lib.cultura.live', 35051),
    'sbt_live': ('resources.lib.sbt.live', 35072),
    'record_live': ('resources.lib.record.live', 35056),
    'band_live': ('resources.lib.band.live', 35058),
    'gazeta_live': ('resources.lib.gazeta.live', 35062),
    'cnn_live': ('resources.lib.cnn.live', 35064),
    'others_live': ('resources.lib.others.live', 35470),
    'radios': ('resources.lib.radio.live', 35471),
}
PROVIDER_PLAY = {
    'play_cultura': 'resources.lib.cultura.live',
    'play_sbt': 'resources.lib.sbt.live',
    'play_record': 'resources.lib.record.live',
    'play_band': 'resources.lib.band.live',
    'play_gazeta': 'resources.lib.gazeta.live',
    'play_cnn': 'resources.lib.cnn.live',
    'play_others': 'resources.lib.others.live',
    'play_radio': 'resources.lib.radio.live',
}
# Actions that only open a dialog: module and function
DIALOG_ACTIONS = {
    'other_sign_ins': ('resources.lib.accounts', 'other_sign_ins'),
    'globo_sign_out': ('resources.lib.accounts', 'sign_out_globo'),
    'sbt_sign_out': ('resources.lib.accounts', 'sign_out_sbt'),
    'sbt_choose_profile': ('resources.lib.sbt.auth', 'choose_profile'),
    'stations_by_state': ('resources.lib.stations', 'choose_states'),
    'stations_choose': ('resources.lib.stations', 'choose_stations'),
    'stations_reset': ('resources.lib.stations', 'reset'),
    'pluto_choose_groups': ('resources.lib.pluto.choices', 'choose_groups'),
    'pluto_choose_channels': ('resources.lib.pluto.choices', 'choose_channels'),
    'pluto_show_all': ('resources.lib.pluto.choices', 'show_all'),
    'hbo_choose_profile': ('resources.lib.hbo.account', 'choose_profile'),
    'hbo_sign_out': ('resources.lib.hbo.account', 'sign_out'),
    'noads_list': ('resources.lib.noads_list', 'choose'),
}


def _noads_refresh(params):
    from resources.lib import noads_list
    noads_list.refresh()


def _refresh_extra_epg(params):
    from resources.lib.core import extra_epg
    extra_epg.refresh()


def _tv_mode(params):
    action = params['action']
    from resources.lib import tv_mode
    if action == 'tv_setup':
        if kodi.get_handle() >= 0:
            kodi.end_directory(succeeded=False)
        tv_mode.setup()
    else:
        tv_mode.refresh()


def _live(params):
    separate_open = kodi.setting_bool('separate_open_channels', False)
    items = channels.get_globo_channels()
    if not separate_open:
        items.extend(channels.get_open_channels())
    category = kodi.lang(35065) if separate_open else kodi.lang(32001)
    menu.render_live(items, category=category)


def _provider_live(params):
    action = params['action']
    module_path, label = PROVIDER_LIVE[action]
    menu.render_items(
        importlib.import_module(module_path).get_live_channels(),
        content='episodes',
        category=kodi.lang(label),
        cache_to_disc=False,
    )


def _provider_play(params):
    action = params['action']
    module = importlib.import_module(PROVIDER_PLAY[action])
    module.play_channel(channel_id=params.get('id', ''), title=params.get('title', ''))


def _open_dialog(params):
    action = params['action']
    if kodi.get_handle() >= 0:
        kodi.end_directory(succeeded=False)
    module_path, function = DIALOG_ACTIONS[action]
    getattr(importlib.import_module(module_path), function)()


def _open_live(params):
    menu.render_live(channels.get_open_channels(), category=kodi.lang(35066))


def _sbt_vod(params):
    from resources.lib.sbt import vod as sbt_vod
    menu.render_items(
        sbt_vod.get_vod_root(),
        category=kodi.lang(35072),
        cache_to_disc=False,
    )


def _sbt_account_status(params):
    from resources.lib.sbt import auth as sbt_auth
    if kodi.get_handle() >= 0:
        kodi.end_directory(succeeded=False)
    sbt_auth.show_account_status()
    kodi.refresh()


def _sbt_sign_in(params):
    from resources.lib.sbt import auth as sbt_auth
    if kodi.get_handle() >= 0:
        kodi.end_directory(succeeded=False)
    if sbt_auth.sign_in():
        kodi.refresh()


def _sbt_keep_alive(params):
    from resources.lib.sbt import session as sbt_session
    sbt_session.keep_alive()


def _sbt_continue_watching(params):
    from resources.lib.sbt import vod as sbt_vod
    menu.render_items(
        sbt_vod.get_continue_watching_items(),
        content='episodes',
        category=kodi.lang(35098),
        cache_to_disc=False,
    )


def _sbt_my_list(params):
    from resources.lib.sbt import vod as sbt_vod
    menu.render_items(
        sbt_vod.get_my_list_items(),
        content='tvshows',
        category=kodi.lang(35099),
        cache_to_disc=False,
    )


def _sbt_kids(params):
    from resources.lib.sbt import vod as sbt_vod
    menu.render_items(
        sbt_vod.get_kids_root(),
        category=kodi.lang(35095),
        cache_to_disc=False,
    )


def _sbt_playlist(params):
    from resources.lib.sbt import vod as sbt_vod
    playlist_id = params.get('id', '')
    page = int(params.get('page', 1))
    menu.render_items(
        sbt_vod.get_playlist(playlist_id, page=page),
        content='tvshows',
        category=params.get('title') or kodi.lang(35072),
    )


def _sbt_title(params):
    from resources.lib.sbt import vod as sbt_vod
    title_id = params.get('id', '')
    page = int(params.get('page', 1))
    menu.render_items(
        sbt_vod.get_title(title_id, page=page),
        content='episodes',
        category=params.get('title') or kodi.lang(35072),
    )


def _sbt_season(params):
    from resources.lib.sbt import vod as sbt_vod
    season_id = params.get('id', '')
    show_id = params.get('show_id', '')
    page = int(params.get('page', 1))
    menu.render_items(
        sbt_vod.get_season_episodes(season_id, page=page, show_id=show_id),
        content='episodes',
        category=params.get('title') or kodi.lang(35072),
    )


def _sbt_search(params):
    from resources.lib.sbt import vod as sbt_vod
    query = params.get('q')
    if not query:
        query = kodi.prompt_input(kodi.lang(35093))
    if not query:
        kodi.end_directory(succeeded=False)
        return
    results = sbt_vod.search(query)
    if not results:
        kodi.ok_dialog(kodi.lang(35093), kodi.lang(34141))
        kodi.end_directory(succeeded=False)
        return
    menu.render_items(results, content='episodes', category=f'+SBT: {query}')


def _play_sbt_vod(params):
    from resources.lib.sbt import vod as sbt_vod
    video_id = params.get('id', '')
    if not video_id:
        kodi.notify(kodi.lang(34101), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item('+SBT'), succeeded=False)
        return
    resume = int(params.get('resume') or 0)
    total = int(params.get('total') or 0)
    sbt_vod.play_video(video_id=video_id, title=params.get('title', ''), resume=resume, total=total)


def _band_videos(params):
    from resources.lib.band import vod as band_vod
    menu.render_items(
        band_vod.get_video_items(page=int(params.get('page') or 1)),
        content='videos',
        category=kodi.lang(35206),
        cache_to_disc=False,
    )


def _play_band_video(params):
    from resources.lib.band import vod as band_vod
    band_vod.play_video(params.get('id', ''), title=params.get('title', ''))


def _pluto(params):
    menu.render_pluto()


def _pluto_live(params):
    from resources.lib.pluto import live as pluto_live
    country = params.get('country', '')
    items = pluto_live.get_live_menu(country)
    if country and not items:
        kodi.end_directory(succeeded=False)
        kodi.notify(kodi.lang(35340, 'Pluto TV'), icon='WARNING')
        return
    menu.render_items(items, category=params.get('title') or kodi.lang(35213), cache_to_disc=False)


def _pluto_countries(params):
    from resources.lib.pluto import countries
    menu.render_items(countries.get_items(), category=kodi.lang(35290), cache_to_disc=False)


def _my_channels(params):
    from resources.lib import my_channels
    menu.render_live(my_channels.get_items(), category=kodi.lang(35291))


def _change_my_channels(params):
    action = params['action']
    from resources.lib import my_channels
    change = {'my_channels_add': my_channels.add, 'my_channels_remove': my_channels.remove}
    change.get(action, my_channels.move_to_top)(params)


def _pluto_channels(params):
    from resources.lib.pluto import live as pluto_live
    menu.render_live(
        pluto_live.get_live_channels(params.get('id', ''), params.get('country', '')),
        category=params.get('title') or kodi.lang(35213),
    )


def _pluto_vod(params):
    from resources.lib.pluto import vod as pluto_vod
    menu.render_items(pluto_vod.get_categories(), category=kodi.lang(35256))


def _pluto_vod_category(params):
    from resources.lib.pluto import vod as pluto_vod
    title = params.get('title', '')
    menu.render_items(
        pluto_vod.get_category(params.get('id', ''), title=title, page=int(params.get('page', 1))),
        content='movies',
        category=title or kodi.lang(35256),
    )


def _pluto_series(params):
    from resources.lib.pluto import vod as pluto_vod
    season = params.get('season')
    items = pluto_vod.get_series(params.get('id', ''), int(season) if season else None)
    has_seasons = bool(items) and not items[0].get('is_playable')
    menu.render_items(
        items,
        content='seasons' if has_seasons else 'episodes',
        category=params.get('title') or kodi.lang(35256),
    )


def _pluto_search(params):
    from resources.lib.pluto import vod as pluto_vod
    query = params.get('q') or kodi.prompt_input(kodi.lang(35215))
    if not query:
        kodi.end_directory(succeeded=False)
        return
    results = pluto_vod.search(query)
    if not results:
        kodi.ok_dialog(kodi.lang(35215), kodi.lang(34141))
        kodi.end_directory(succeeded=False)
        return
    menu.render_items(results, content='videos', category=f'Pluto TV: {query}')


def _play_pluto(params):
    action = params['action']
    from resources.lib.pluto import vod as pluto_vod
    kind = 'channel' if action == 'play_pluto' else 'episode'
    pluto_vod.play(kind, params.get('id', ''), title=params.get('title', ''))


def _play_hbo(params):
    from resources.lib.hbo import player as hbo_player
    hbo_player.play(params.get('id', ''), title=params.get('title', ''), live=params.get('live') == '1')


def _vod(params):
    menu.render_items(vod.get_vod_root(), category=kodi.lang(31100), cache_to_disc=False)


def _categories(params):
    page = int(params.get('page', 1))
    menu.render_items(vod.get_categories(page), content='tvshows', category=kodi.lang(35016))


def _channels(params):
    page = int(params.get('page', 1))
    menu.render_items(vod.get_channels(page), content='tvshows', category=kodi.lang(35017))


def _page(params):
    page_id = params.get('id', '')
    page_type = params.get('type', 'CATEGORIES')
    menu.render_items(vod.get_page(page_id, page_type), content='tvshows')


def _offer(params):
    offer_id = params.get('id', '')
    page = int(params.get('page', 1))
    menu.render_items(vod.get_offer(offer_id, page), content='episodes')


def _title(params):
    title_id = params.get('id', '')
    page = int(params.get('page', 1))
    menu.render_items(vod.get_title(title_id, page), content='episodes')


def _episodes(params):
    title_id = params.get('title_id', '')
    season_id = params.get('season_id', '')
    page = int(params.get('page', 1))
    menu.render_items(vod.get_season_episodes(title_id, season_id, page), content='episodes')


def _search(params):
    query = params.get('q')
    if not query:
        query = kodi.prompt_input(kodi.lang(32010))
    if not query:
        kodi.end_directory(succeeded=False)
        return
    page = int(params.get('page', 1))
    results = vod.search(query, page)
    if not results:
        kodi.ok_dialog(kodi.lang(32010), kodi.lang(34141))
        kodi.end_directory(succeeded=False)
        return
    menu.render_items(results, content='episodes', category=f'{kodi.lang(32010)}: {query}')


def _search_all(params):
    from resources.lib import search
    query = params.get('q') or kodi.prompt_input(kodi.lang(32010))
    if not query:
        kodi.end_directory(succeeded=False)
        return
    results = search.search_all(query)
    if not results:
        kodi.ok_dialog(kodi.lang(32010), kodi.lang(34141))
        kodi.end_directory(succeeded=False)
        return
    menu.render_items(results, category=f'{kodi.lang(32010)}: {query}')


def _play(params):
    video_id = params.get('id')
    if not video_id:
        kodi.notify(kodi.lang(34101), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item('Globoplay'), succeeded=False)
        return
    is_live = params.get('live') == '1'
    lat = params.get('lat')
    lon = params.get('lon')
    title = params.get('title', '')
    player = playback.GloboPlayer()
    player.play(video_id=video_id, is_live=is_live, lat=lat, lon=lon, title=title)


def _globo_sign_in(params):
    from resources.lib.globo import code_login as globo_login
    if kodi.get_handle() >= 0:
        kodi.end_directory(succeeded=False)
    if globo_login.sign_in():
        kodi.notify(kodi.lang(35300, 'Globo'))
        kodi.refresh()


def _clear_cache(params):
    if kodi.yesno_dialog(kodi.lang(32056)):
        cache.clear_all()
        kodi.notify(kodi.lang(32057), icon='INFO')


def _open_settings(params):
    kodi.end_directory(succeeded=False)
    kodi.open_settings()


def _refresh(params):
    kodi.refresh()


def _hbo(params):
    action = params['action']
    from resources.lib.hbo import account, catalog
    if action == 'hbo_sign_in':
        if kodi.get_handle() >= 0:
            kodi.end_directory(succeeded=False)
        if account.sign_in():
            kodi.refresh()
        return

    title = params.get('title') or kodi.lang(35283)
    page = int(params.get('page') or 1)
    content = 'videos'
    try:
        if action == 'hbo_page':
            items = catalog.get_page(params.get('route', ''))
        elif action == 'hbo_collection':
            items = catalog.get_collection(params.get('id', ''), title, page)
        elif action == 'hbo_series':
            season = params.get('season')
            items = catalog.get_series(params.get('id', ''), title, int(season) if season else None, page)
            content = 'episodes' if items and items[0].get('is_playable') else 'seasons'
            if not items:
                kodi.end_directory(succeeded=False)
                kodi.ok_dialog(title, kodi.lang(35289))
                return
        elif action == 'hbo_search':
            query = params.get('q') or kodi.prompt_input(kodi.lang(35285))
            if not query:
                kodi.end_directory(succeeded=False)
                return
            items, title = catalog.search(query, page), f'{kodi.lang(35283)}: {query}'
            if not items:
                kodi.ok_dialog(kodi.lang(35285), kodi.lang(34141))
                kodi.end_directory(succeeded=False)
                return
        else:
            items, content = catalog.get_root(), None
    except Exception as exc:
        kodi.end_directory(succeeded=False)
        account.report(exc)
        return
    # Not kept by Kodi: signing in and changing the profile change every list
    menu.render_items(items, content=content, category=title, cache_to_disc=False)


ROUTES = {
    'root': lambda _: menu.render_root(),
    'noads_refresh': _noads_refresh,
    'refresh_extra_epg': _refresh_extra_epg,
    'tv_export': _tv_mode,
    'tv_setup': _tv_mode,
    'live': _live,
    **dict.fromkeys(PROVIDER_LIVE, _provider_live),
    **dict.fromkeys(PROVIDER_PLAY, _provider_play),
    **dict.fromkeys(DIALOG_ACTIONS, _open_dialog),
    'open_live': _open_live,
    'sbt_vod': _sbt_vod,
    'sbt_account_status': _sbt_account_status,
    'sbt_sign_in': _sbt_sign_in,
    'sbt_keep_alive': _sbt_keep_alive,
    'sbt_continue_watching': _sbt_continue_watching,
    'sbt_my_list': _sbt_my_list,
    'sbt_kids': _sbt_kids,
    'sbt_playlist': _sbt_playlist,
    'sbt_title': _sbt_title,
    'sbt_season': _sbt_season,
    'sbt_search': _sbt_search,
    'play_sbt_vod': _play_sbt_vod,
    'band_videos': _band_videos,
    'play_band_video': _play_band_video,
    'pluto': _pluto,
    'pluto_live': _pluto_live,
    'pluto_countries': _pluto_countries,
    'my_channels': _my_channels,
    'my_channels_add': _change_my_channels,
    'my_channels_remove': _change_my_channels,
    'my_channels_top': _change_my_channels,
    'pluto_channels': _pluto_channels,
    'pluto_vod': _pluto_vod,
    'pluto_vod_category': _pluto_vod_category,
    'pluto_series': _pluto_series,
    'pluto_search': _pluto_search,
    'play_pluto': _play_pluto,
    'play_pluto_vod': _play_pluto,
    'play_hbo': _play_hbo,
    'vod': _vod,
    'categories': _categories,
    'channels': _channels,
    'page': _page,
    'offer': _offer,
    'title': _title,
    'episodes': _episodes,
    'search': _search,
    'search_all': _search_all,
    'play': _play,
    'globo_sign_in': _globo_sign_in,
    'clear_cache': _clear_cache,
    'open_settings': _open_settings,
    'refresh': _refresh,
    'hbo': _hbo,
    'hbo_sign_in': _hbo,
    'hbo_page': _hbo,
    'hbo_collection': _hbo,
    'hbo_series': _hbo,
    'hbo_search': _hbo,
}


def run(params):
    """Open what the address asks for; without an action, the main menu."""
    params = dict(params or {})
    params['action'] = params.get('action') or 'root'
    kodi.log(f'Route {params}')
    handler = ROUTES.get(params['action'])
    if not handler:
        kodi.log_warning(f"Unknown action: {params['action']}")
        handler = ROUTES['root']
    handler(params)
