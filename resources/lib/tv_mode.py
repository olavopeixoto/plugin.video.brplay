"""Kodi TV mode: M3U channel list and XMLTV guide read by PVR IPTV Simple Client."""

import glob
import json
import os
import time
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

import xbmc
import xbmcgui
import xbmcvfs

from resources.lib import channels, stations, tv_choices
from resources.lib.core import cache, extra_epg, kodi
from resources.lib.pluto import choices as pluto_choices

PVR_ADDON_ID = 'pvr.iptvsimple'
PLAYLIST_FILE = 'tv_channels.m3u8'
GUIDE_FILE = 'tv_guide.xml'
GUIDE_DAYS = 2
PREVIOUS_KEY = cache.make_key('tv_mode_channels', 1)
CHOICES_KEY = cache.make_key('tv_mode_choices', 1)
PREVIOUS_KEEP_SECONDS = 7 * 24 * 3600
DEFAULT_PROGRAM_SECONDS = 3600
# How often IPTV Simple reads the local files again
RELOAD_MINUTES = 15

GROUPS = {
    'play': 'Globo e Globoplay',
    'play_band': 'Band',
    'play_record': 'Record',
    'play_sbt': 'SBT',
    'play_cultura': 'TV Cultura',
}
OTHER_GROUP = 'Outros canais'
RADIO_GROUP = 'Rádios'
PLUTO = 'enable_pluto'
# Pluto TV has almost 200 channels: a range of its own keeps the other numbers short and stable
PLUTO_FIRST_NUMBER = 600
RADIOS = 'enable_radios'


def _to_entry(item):
    """Reduce a channel item to what the playlist and the guide need."""
    name = channels.channel_name(item)
    action = item.get('play_action') or 'play'
    # The URL must not change between updates: Kodi identifies the channel by it
    params = {'id': item['id'], 'live': '1', 'title': name}
    if item.get('lat') and item.get('lon'):
        params.update(lat=item['lat'], lon=item['lon'])
    group = RADIO_GROUP if item.get('is_radio') else item.get('group') or GROUPS.get(action, OTHER_GROUP)
    if action == 'play_record' and not name.startswith('Record'):
        group = 'RecordPlus'
    art = item.get('art') or {}
    logo = art.get('clearlogo') or art.get('icon') or ''
    return {
        'tvg_id': f"brplay.{action}.{item['id']}.{item.get('affiliate_code') or ''}".rstrip('.'),
        'name': name,
        'group': group,
        'logo': logo if '://' in logo else '',
        'url': kodi.build_url(action, **params),
        'programs': item.get('schedule') or [],
        # Kodi lists the radios apart from the television channels
        'is_radio': bool(item.get('is_radio')),
        'number': item.get('number'),
    }


def _get_pluto_entries():
    from resources.lib.pluto import live as pluto_live
    try:
        return [_to_entry(item) for item in pluto_live.get_tv_channels(hours=GUIDE_DAYS * 24)]
    except Exception as exc:
        kodi.log(f'TV mode: Pluto TV channels unavailable: {exc}')
        return []


def _collect(force):
    """Return the entries of every provider, keeping the previous ones when a provider fails.

    A much shorter list counts as a failure, unless the user changed what that provider shows.
    """
    try:
        globo = channels.get_globo_channels(days=GUIDE_DAYS, with_events=False)
    except Exception as exc:
        kodi.log(f'TV mode: Globo channels unavailable: {exc}')
        globo = []
    current = {'globo': [_to_entry(item) for item in globo]}
    by_provider = channels.get_open_channels_by_provider()
    for provider, items in by_provider.items():
        current[provider] = [_to_entry(item) for item in items]
    if kodi.setting_bool(PLUTO, True) and kodi.setting_bool('pluto_tv_mode', True):
        current[PLUTO] = _get_pluto_entries()
    if kodi.setting_bool(RADIOS, True) and kodi.setting_bool('radio_tv_mode', True):
        from resources.lib.radio import live as radio_live
        current[RADIOS] = [_to_entry(item) for item in radio_live.get_live_channels()]

    previous = cache.get(PREVIOUS_KEY, PREVIOUS_KEEP_SECONDS) or {}
    known_choices = cache.get(CHOICES_KEY, PREVIOUS_KEEP_SECONDS) or {}
    choices = tv_choices.read(kodi.setting)
    choices[PLUTO].append(pluto_choices.load())
    choices['globo'].append(stations.load(stations.GLOBO))
    choices['enable_record'].append(stations.load(stations.RECORD))
    choices['enable_band'].append(stations.load(stations.BAND))
    for provider, entries in current.items():
        old = previous.get(provider) or []
        is_new_choice = bool(entries) and choices.get(provider) != known_choices.get(provider)
        if not force and not is_new_choice and len(entries) * 2 < len(old):
            kodi.log(f'TV mode: {provider} incomplete; previous list kept')
            current[provider] = old
            # Still pending when the choice changed but the provider returned nothing
            choices[provider] = known_choices.get(provider)
    cache.set_value(PREVIOUS_KEY, current)
    cache.set_value(CHOICES_KEY, choices)

    others = [entry for provider, entries in current.items() if provider not in ('globo', PLUTO, RADIOS) for entry in entries]
    others.sort(key=lambda entry: channels.sort_key(entry['name']))
    entries = current['globo'] + others
    for number, entry in enumerate(entries, start=1):
        entry['number'] = number
    pluto = current.get(PLUTO) or []
    first_number = kodi.setting_int('pluto_tv_first_number', PLUTO_FIRST_NUMBER)
    for number, entry in enumerate(pluto, start=max(first_number, len(entries) + 1)):
        entry['number'] = number
    # The radios keep their own numbers, which Kodi counts apart
    return entries + pluto + (current.get(RADIOS) or [])


def _m3u_attribute(value):
    return ' '.join(str(value).replace('"', "'").split())


def _build_playlist(entries):
    lines = ['#EXTM3U']
    for entry in entries:
        attributes = {
            'tvg-id': entry['tvg_id'],
            'tvg-chno': entry['number'],
            'tvg-logo': entry['logo'],
            'group-title': entry['group'],
            'radio': 'true' if entry.get('is_radio') else '',
        }
        text = ' '.join(f'{key}="{_m3u_attribute(value)}"' for key, value in attributes.items() if value)
        lines.append(f"#EXTINF:-1 {text},{_m3u_attribute(entry['name'])}")
        lines.append(entry['url'])
    return '\n'.join(lines) + '\n'


def _xmltv_time(timestamp):
    return time.strftime('%Y%m%d%H%M%S +0000', time.gmtime(timestamp))


def _build_guide(entries):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<tv generator-info-name="BR play">']
    for entry in entries:
        lines.append(
            f"<channel id={quoteattr(entry['tvg_id'])}><display-name>{escape(entry['name'])}</display-name></channel>"
        )
    for entry in entries:
        programs = sorted(entry['programs'], key=lambda program: program[0])
        for index, program in enumerate(programs):
            start, end, title = program[:3]
            following = programs[index + 1][0] if index + 1 < len(programs) else 0
            if not end:
                end = min(following or start + DEFAULT_PROGRAM_SECONDS, start + DEFAULT_PROGRAM_SECONDS)
            if following > start:
                end = min(end, following)
            if not title or end <= start:
                continue
            description = program[3] if len(program) > 3 else ''
            lines.append(
                f'<programme start="{_xmltv_time(start)}" stop="{_xmltv_time(end)}" '
                f"channel={quoteattr(entry['tvg_id'])}><title>{escape(title)}</title>"
                + (f'<desc>{escape(description)}</desc>' if description else '')
                + '</programme>'
            )
    lines.append('</tv>')
    # Control characters are not allowed in XML
    return ''.join(ch for ch in '\n'.join(lines) if ch >= ' ' or ch in '\n\t')


def _write(name, text):
    path = os.path.join(kodi.DATA_PATH, name)
    with open(f'{path}.tmp', 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(text)
    for _ in range(5):
        try:
            os.replace(f'{path}.tmp', path)
            return
        except PermissionError:
            # Windows refuses while IPTV Simple is reading the file
            kodi.monitor.waitForAbort(1)
    kodi.log(f'TV mode: {name} in use; postponed to the next update')


def export(force=False):
    """Write the playlist and the guide; return how many channels they have."""
    kodi.ensure_data_dir()
    extra_epg.ensure_fresh()
    entries = _collect(force)
    if not entries:
        return 0
    _write(GUIDE_FILE, _build_guide(entries))
    _write(PLAYLIST_FILE, _build_playlist(entries))
    kodi.log(f'TV mode: {len(entries)} channels exported')
    return len(entries)


def _json_rpc(method, **params):
    request = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get('result')


def _is_pvr_installed():
    return bool(_json_rpc('Addons.GetAddonDetails', addonid=PVR_ADDON_ID))


def _read_instance(path):
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return None
    return root if root.tag == 'settings' else None


def _find_instance(folder, playlist):
    """Return (file, settings) of our IPTV Simple instance, an unused one, or a new one."""
    instances = {}
    for path in glob.glob(os.path.join(glob.escape(folder), 'instance-settings-*.xml')):
        number = os.path.basename(path)[len('instance-settings-'):-len('.xml')]
        if number.isdigit():
            instances[int(number)] = (path, _read_instance(path))

    def value(root, key):
        return (root.findtext(f"setting[@id='{key}']") or '').strip()

    known = [(path, root) for _, (path, root) in sorted(instances.items()) if root is not None]
    for path, root in known:
        if value(root, 'm3uPath') == playlist:
            return path, root
    for path, root in known:
        if not value(root, 'm3uPath') and not value(root, 'm3uUrl'):
            return path, root
    new_path = os.path.join(folder, f'instance-settings-{max(instances, default=0) + 1}.xml')
    return new_path, ET.Element('settings', version='2')


def _configure_pvr():
    """Point one IPTV Simple instance to our files, leaving the lists the user already has alone."""
    folder = xbmcvfs.translatePath(f'special://profile/addon_data/{PVR_ADDON_ID}/')
    os.makedirs(folder, exist_ok=True)
    data_folder = f'special://profile/addon_data/{kodi.ADDON_ID}/'
    playlist = data_folder + PLAYLIST_FILE
    values = {
        'kodi_addon_instance_name': 'BR play',
        'kodi_addon_instance_enabled': 'true',
        'm3uPathType': '0',
        'm3uPath': playlist,
        'm3uRefreshMode': '1',
        'm3uRefreshIntervalMins': str(RELOAD_MINUTES),
        'epgPathType': '0',
        'epgPath': data_folder + GUIDE_FILE,
    }
    # The client only reads the file when it starts, and could overwrite it while running
    _json_rpc('Addons.SetAddonEnabled', addonid=PVR_ADDON_ID, enabled=False)
    try:
        kodi.monitor.waitForAbort(1)
        path, root = _find_instance(folder, playlist)
        for key, text in values.items():
            node = root.find(f"setting[@id='{key}']")
            if node is None:
                node = ET.SubElement(root, 'setting', id=key)
            node.attrib.pop('default', None)
            node.text = text
        ET.ElementTree(root).write(f'{path}.tmp', encoding='utf-8')
        os.replace(f'{path}.tmp', path)
    finally:
        _json_rpc('Addons.SetAddonEnabled', addonid=PVR_ADDON_ID, enabled=True)


def _read_playlist():
    try:
        with open(os.path.join(kodi.DATA_PATH, PLAYLIST_FILE), encoding='utf-8') as file:
            return file.read()
    except OSError:
        return ''


def refresh():
    """Export the files and, when the channel list changed, make IPTV Simple read it right away."""
    before = _read_playlist()
    if not export() or _read_playlist() == before:
        return
    details = _json_rpc('Addons.GetAddonDetails', addonid=PVR_ADDON_ID, properties=['enabled']) or {}
    # While something plays, leave it to the client's own periodic reload
    if not (details.get('addon') or {}).get('enabled') or xbmc.Player().isPlaying():
        return
    _json_rpc('Addons.SetAddonEnabled', addonid=PVR_ADDON_ID, enabled=False)
    try:
        kodi.monitor.waitForAbort(1)
    finally:
        _json_rpc('Addons.SetAddonEnabled', addonid=PVR_ADDON_ID, enabled=True)


def setup():
    """Create the channel list and connect it to IPTV Simple."""
    if not _is_pvr_installed():
        xbmc.executebuiltin(f'InstallAddon({PVR_ADDON_ID})', True)
        if not _is_pvr_installed():
            kodi.ok_dialog(kodi.lang(35211), kodi.lang(35411))
            return
    progress = xbmcgui.DialogProgressBG()
    progress.create(kodi.lang(35211), kodi.lang(35412))
    try:
        total = export(force=True)
        if total:
            progress.update(80, message=kodi.lang(35413))
            _configure_pvr()
            kodi.set_setting('tv_mode', 'true')
    finally:
        progress.close()
    if total:
        kodi.ok_dialog(kodi.lang(35211), kodi.lang(35414, total))
    else:
        kodi.ok_dialog(kodi.lang(35211), kodi.lang(35415))
