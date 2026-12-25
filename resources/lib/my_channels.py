"""Live channels the user marked as favorites, from any service, in the order they were added."""

from resources.lib.core import choice_file, kodi

FILE_NAME = 'my_channels.json'
# What the player needs to open the channel, and what the list shows
FIELDS = ('play', 'id', 'lat', 'lon', 'name', 'logo')


def _load():
    channels = choice_file.read(FILE_NAME).get('channels')
    return [entry for entry in channels if isinstance(entry, dict)] if isinstance(channels, list) else []


def _key(entry):
    return entry.get('play'), entry.get('id'), entry.get('lat') or '', entry.get('lon') or ''


def _save(channels):
    choice_file.write(FILE_NAME, {'channels': channels})


def has_any():
    return bool(_load())


def add(params):
    entry = {field: params.get(field, '') for field in FIELDS}
    channels = _load()
    if entry['play'] and entry['id'] and _key(entry) not in map(_key, channels):
        _save(channels + [entry])
    kodi.notify(kodi.lang(35350, entry['name']))


def remove(params):
    _save([entry for entry in _load() if _key(entry) != _key(params)])
    kodi.notify(kodi.lang(35351, params.get('name', '')))
    kodi.refresh()


def move_to_top(params):
    # sorted keeps the order of the others
    _save(sorted(_load(), key=lambda entry: _key(entry) != _key(params)))
    kodi.refresh()


def get_items():
    from resources.lib.pluto import api, countries
    enabled = ['', *countries.enabled()]
    items = []
    for entry in _load():
        if entry.get('play') == 'play_pluto' and api.split_id(entry.get('id'))[0] not in enabled:
            continue
        logo = entry.get('logo') or kodi.icon_default()
        items.append(
            {
                'is_playable': True,
                'play_action': entry['play'],
                'live': True,
                'id': entry['id'],
                'lat': entry.get('lat'),
                'lon': entry.get('lon'),
                'label': f"[B]{entry['name']}[/B]",
                'meta': {'title': entry['name'], 'tvshowtitle': entry['name'], 'mediatype': 'episode'},
                'art': {'icon': logo, 'thumb': logo, 'clearlogo': logo, 'fanart': kodi.fanart_default()},
                'can_move': True,
            }
        )
    return items


def context_menu():
    """Return a function that gives the menu options of one live channel; the file is read only once."""
    known = set(map(_key, _load()))

    def options(entry):
        meta, art = entry.get('meta') or {}, entry.get('art') or {}
        name = meta.get('tvshowtitle') or meta.get('title') or entry.get('label') or ''
        for tag in ('[B]', '[/B]', '[I]', '[/I]'):
            name = name.replace(tag, '')
        channel = {
            'play': entry.get('play_action') or 'play',
            'id': str(entry['id']),
            'lat': str(entry.get('lat') or ''),
            'lon': str(entry.get('lon') or ''),
            'name': name.strip()[:120],
        }
        if not (channel['lat'] and channel['lon']):
            channel['lat'] = channel['lon'] = ''
        if _key(channel) not in known:
            channel['logo'] = art.get('clearlogo') or art.get('thumb') or art.get('icon') or ''
            return [(kodi.lang(35292), f"RunPlugin({kodi.build_url('my_channels_add', **channel)})")]
        result = [(kodi.lang(35293), f"RunPlugin({kodi.build_url('my_channels_remove', **channel)})")]
        if entry.get('can_move'):
            result.insert(0, (kodi.lang(35295), f"RunPlugin({kodi.build_url('my_channels_top', **channel)})"))
        return result

    return options
