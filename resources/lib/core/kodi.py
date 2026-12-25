
import json
import os
import re
import sys
import traceback
from urllib.parse import urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

_ADDON = xbmcaddon.Addon()
ADDON_ID = _ADDON.getAddonInfo('id')
ADDON_PATH = xbmcvfs.translatePath(_ADDON.getAddonInfo('path'))
DATA_PATH = xbmcvfs.translatePath(_ADDON.getAddonInfo('profile'))
MEDIA_PATH = os.path.join(ADDON_PATH, 'resources', 'media')
CACHE_FILE = os.path.join(DATA_PATH, 'cache_v3.db')

monitor = xbmc.Monitor()
dialog = xbmcgui.Dialog()

_inputstream_available = None

_QUERY_RE = re.compile(r'\?[^\s"\'<>]*=[^\s"\'<>]*')
_CREDENTIALS_RE = re.compile(r'://[^/\s@]+@')
_TOKEN_RE = re.compile(r'\beyJ[\w-]+(?:\.[\w-]+)+|(?i:\b(?:hdn\w+|hmac|\w*token|\w*jwt|glbid)=[^\s"\'&;/]+)')
_LOCAL_SERVER_RE = re.compile(r'(http://127\.0\.0\.1:\d+)/[\w-]+')


def addon_info(key):
    return _ADDON.getAddonInfo(key)


def lang(string_id, *args):
    """Return a localized string; args fill its numbered placeholders, as in {0}."""
    text = _ADDON.getLocalizedString(string_id)
    return text.format(*args) if args else text


def setting(key, default=''):
    value = _ADDON.getSetting(key)
    return value if value != '' else default


def setting_bool(key, default=False):
    value = _ADDON.getSetting(key)
    if value == '':
        return default
    return value.lower() == 'true'


def setting_int(key, default=0):
    try:
        return int(_ADDON.getSetting(key))
    except (TypeError, ValueError):
        return default


def set_setting(key, value):
    _ADDON.setSetting(key, str(value) if value is not None else '')


def open_settings():
    _ADDON.openSettings()


def get_handle():
    try:
        return int(sys.argv[1])
    except (IndexError, ValueError):
        return -1


def get_base_url():
    return f'plugin://{ADDON_ID}/'


def build_url(action, **params):
    """Build a short, PVR/IPTV-Simple-safe plugin URL without serialized JSON blobs."""
    clean = {'action': action}
    for key, value in params.items():
        if value is not None and value != '':
            clean[key] = str(value)
    return f"{get_base_url()}?{urlencode(clean)}"


def media(filename, fallback=None):
    path = os.path.join(MEDIA_PATH, filename)
    if os.path.isfile(path):
        return path
    return fallback or ''


def channel_logo(name):
    """Path of a bundled channel logo that the add-on lists and Kodi's TV mode can both read."""
    return f'special://home/addons/{ADDON_ID}/resources/media/logos/{name}.png'


def fanart_default():
    path = os.path.join(ADDON_PATH, 'fanart.jpg')
    if os.path.isfile(path):
        return path
    return media('globoplay_bg_fhd.png')


def icon_default():
    path = os.path.join(ADDON_PATH, 'icon.png')
    if os.path.isfile(path):
        return path
    return media('globoplay.png')


def ensure_data_dir():
    if not xbmcvfs.exists(DATA_PATH):
        xbmcvfs.mkdirs(DATA_PATH)


def delete_file(path):
    if xbmcvfs.exists(path):
        return xbmcvfs.delete(path)
    return False


def redact(text):
    """Remove from a log message what gives access to an account or a stream: queries, tokens and credentials."""
    text = _LOCAL_SERVER_RE.sub(r'\1/***', str(text))
    text = _CREDENTIALS_RE.sub('://***@', text)
    return _TOKEN_RE.sub('***', _QUERY_RE.sub('?***', text))


def log(msg, level=xbmc.LOGDEBUG):
    """Write to the Kodi log. The detailed logging setting shows debug messages without Kodi's own debug mode."""
    if level == xbmc.LOGDEBUG and setting_bool('enable_log', False):
        level = xbmc.LOGINFO
    xbmc.log(f'[{ADDON_ID}] {redact(msg)}', level)


def log_warning(msg):
    log(msg, xbmc.LOGWARNING)


def log_error(msg):
    log(msg, xbmc.LOGERROR)


def log_exception(exc=None):
    log(f'{exc or ""}\n{traceback.format_exc()}', xbmc.LOGERROR)


def notify(message, heading=None, icon='INFO', time_ms=3500):
    icon_map = {
        'INFO': xbmcgui.NOTIFICATION_INFO,
        'WARNING': xbmcgui.NOTIFICATION_WARNING,
        'ERROR': xbmcgui.NOTIFICATION_ERROR,
    }
    dialog.notification(
        heading=heading or addon_info('name'),
        message=str(message),
        icon=icon_map.get(icon, icon_default()),
        time=time_ms,
    )


def ok_dialog(heading, message):
    dialog.ok(heading=heading, message=str(message))


def yesno_dialog(message, heading=None):
    return dialog.yesno(heading or addon_info('name'), str(message))


def prompt_input(heading, default='', hidden=False):
    option = xbmcgui.ALPHANUM_HIDE_INPUT if hidden else 0
    return dialog.input(heading, defaultt=default, option=option)


def refresh():
    xbmc.executebuiltin('Container.Refresh')


def sleep(ms):
    xbmc.sleep(ms)


def get_proxy_dict():
    if not setting_bool('use_proxy', False):
        return None
    proxy_url = setting('proxy_url', '').strip()
    if not proxy_url:
        return None
    return {'http': proxy_url, 'https': proxy_url}


def is_inputstream_available():
    global _inputstream_available
    if not setting_bool('enable_inputstream_adaptive', True):
        return False
    if _inputstream_available is None:
        try:
            payload = {
                'jsonrpc': '2.0',
                'id': 1,
                'method': 'Addons.GetAddonDetails',
                'params': {'addonid': 'inputstream.adaptive', 'properties': ['enabled']},
            }
            resp = json.loads(xbmc.executeJSONRPC(json.dumps(payload)))
            _inputstream_available = bool(
                'error' not in resp and resp.get('result', {}).get('addon', {}).get('enabled')
            )
        except Exception as exc:
            log_error(f'Error checking inputstream.adaptive: {exc}')
            _inputstream_available = False
    return _inputstream_available


def _set_numbers(setter, kind, *values):
    """Pass numbers to an InfoTagVideo setter, ignoring what the provider sent in another format."""
    try:
        numbers = [kind(value) for value in values]
    except (TypeError, ValueError):
        return
    setter(*numbers)


def _build_cast(members):
    actors = []
    for idx, member in enumerate(members):
        if isinstance(member, dict):
            actors.append(
                xbmc.Actor(
                    name=str(member.get('name', '')),
                    role=str(member.get('role', '')),
                    order=int(member.get('order', idx)),
                    thumbnail=str(member.get('thumbnail', '')),
                )
            )
        elif member:
            actors.append(xbmc.Actor(name=str(member), order=idx))
    return actors


def apply_video_info(list_item, meta):
    """Fill the video information of a list item from a dictionary of metadata."""
    meta = meta or {}
    tag = list_item.getVideoInfoTag()
    texts = {
        'title': tag.setTitle,
        'tvshowtitle': tag.setTvShowTitle,
        'sorttitle': tag.setSortTitle,
        'plot': tag.setPlot,
        'tagline': tag.setTagLine,
        'mediatype': tag.setMediaType,
        'mpaa': tag.setMpaa,
        'dateadded': tag.setDateAdded,
        'firstaired': tag.setFirstAired,
    }
    lists = {
        'genres': tag.setGenres,
        'countries': tag.setCountries,
        'directors': tag.setDirectors,
        'writers': tag.setWriters,
        'tags': tag.setTags,
    }
    for key, setter in texts.items():
        if meta.get(key):
            setter(str(meta[key]))
    for key, setter in lists.items():
        if meta.get(key):
            setter([str(value) for value in meta[key] if value])
    if meta.get('studio'):
        tag.setStudios(meta['studio'] if isinstance(meta['studio'], list) else [str(meta['studio'])])

    if meta.get('duration'):
        _set_numbers(tag.setDuration, int, meta['duration'])
    if meta.get('year'):
        _set_numbers(tag.setYear, int, meta['year'])
    if meta.get('season') is not None:
        _set_numbers(tag.setSeason, int, meta['season'])
    if meta.get('episode') is not None:
        _set_numbers(tag.setEpisode, int, meta['episode'])
    if meta.get('playcount') is not None:
        _set_numbers(tag.setPlaycount, int, meta['playcount'])
    if meta.get('resume_time') and meta.get('total_time'):
        _set_numbers(tag.setResumePoint, float, meta['resume_time'], meta['total_time'])
    cast = _build_cast(meta.get('cast') or [])
    if cast:
        tag.setCast(cast)


def create_audio_item(label, art, mime_type):
    """Item for a sound without video: Kodi refuses to play it when the item describes a video."""
    item = xbmcgui.ListItem(label=label, offscreen=True)
    item.setArt(art)
    item.getMusicInfoTag().setTitle(label)
    item.setProperty('IsPlayable', 'true')
    item.setMimeType(mime_type)
    item.setContentLookup(False)
    return item


def create_list_item(label, meta=None, art=None, is_playable=False, properties=None):
    item = xbmcgui.ListItem(label=label, offscreen=True)
    if art:
        clean_art = {k: v for k, v in art.items() if v}
        if clean_art:
            item.setArt(clean_art)
    if properties:
        item.setProperties({k: str(v) for k, v in properties.items() if v is not None})
    item.setProperty('IsPlayable', 'true' if is_playable else 'false')
    if meta:
        apply_video_info(item, meta)
    return item


def resolve_url(list_item, succeeded=True):
    handle = get_handle()
    if handle >= 0:
        xbmcplugin.setResolvedUrl(handle, succeeded, list_item)


def end_directory(succeeded=True, content=None, category=None, sort_methods=None, cache_to_disc=True):
    handle = get_handle()
    if handle < 0:
        return
    if sort_methods:
        for method in sort_methods:
            xbmcplugin.addSortMethod(handle, method)
    if category:
        xbmcplugin.setPluginCategory(handle, str(category))
    if content:
        xbmcplugin.setContent(handle, str(content))
    xbmcplugin.endOfDirectory(handle, succeeded=succeeded, updateListing=False, cacheToDisc=cache_to_disc)


def add_directory_item(url, list_item, is_folder=True):
    handle = get_handle()
    if handle >= 0:
        xbmcplugin.addDirectoryItem(handle=handle, url=url, listitem=list_item, isFolder=is_folder)
