"""Live channels of every provider, in the order shown to the user."""

import importlib
import re

from resources.lib.core import kodi
from resources.lib.core.text import sort_key
from resources.lib.globo import live

OPEN_PROVIDERS = (
    ('enable_cultura', 'resources.lib.cultura.live'),
    ('enable_sbt', 'resources.lib.sbt.live'),
    ('enable_band', 'resources.lib.band.live'),
    ('enable_record', 'resources.lib.record.live'),
    ('enable_gazeta', 'resources.lib.gazeta.live'),
    ('enable_cnn', 'resources.lib.cnn.live'),
    ('enable_others', 'resources.lib.others.live'),
)


def channel_name(item):
    """Return the plain channel name, without the current program."""
    meta = item.get('meta') or {}
    name = item.get('channel_name') or meta.get('tvshowtitle') or item.get('label') or ''
    return re.sub(r'\[/?[A-Za-z]+[^\]]*\]', '', name).strip()


def get_globo_channels(days=1, with_events=True):
    """TV Globo stations first, then the other Globoplay channels alphabetically."""
    items = live.get_live_channels(days=days, with_events=with_events) or []
    return sorted(items, key=lambda item: (not item.get('affiliate_code'), sort_key(channel_name(item))))


def get_open_channels_by_provider():
    """Return {provider setting: channels} for the enabled providers; a failed one gets an empty list."""
    result = {}
    for setting_key, module_path in OPEN_PROVIDERS:
        if not kodi.setting_bool(setting_key, True):
            continue
        try:
            items = importlib.import_module(module_path).get_live_channels() or []
        except Exception as exc:
            kodi.log(f'Channels unavailable from {module_path}: {exc}')
            items = []
        result[setting_key] = [item for item in items if item.get('is_playable')]
    return result


def get_open_channels():
    items = [item for provider_items in get_open_channels_by_provider().values() for item in provider_items]
    return sorted(items, key=lambda item: sort_key(channel_name(item)))
