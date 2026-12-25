"""Backup TV guide (XMLTV) for the live channels whose own provider gives no schedule."""

import gzip
import io
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import xbmc

from resources.lib.core import cache, config, http_client, kodi

# Tried in order: the second guide is downloaded only when the first one leaves a channel empty
SOURCES = (
    ('iptv-epg.org', 'https://iptv-epg.org/files/epg-br.xml.gz'),
    ('BrazilTVEPG', 'https://raw.githubusercontent.com/limaalef/BrazilTVEPG/main/claro.xml'),
)
# Add-on item id: channel id in each source above ('' when the source does not have it).
# Only exact matches: Record MG and BA stay out because another region's guide would be wrong, and
# Record News because RecordPlus airs a different schedule from the pay TV channel in these guides.
CHANNELS = {
    'record_sp': ('RecordTVSP.br', 'RECORD - Sao Paulo'),
    'recordplus:rj': ('RecordTVRJ.br', ''),
    'recordplus:brasilia': ('RecordTVBrasil.br', ''),
    'recordplus:6a0ca3130e8ed25962f18b68': ('RecordTVGoiás.br', ''),
    'band_live': ('BandSP.br', 'BAND HD'),
    'band_rio': ('BandRJ.br', ''),
    'tv_cultura': ('Cultura.br', 'CULTURA HD'),
    'gazeta_sp': ('TVGazeta.br', 'GAZETA'),
    'cnn_brasil': ('CNNBrasil.br', 'CNN BRASIL'),
    'sbt_live': ('SBTSP.br', 'SBT São Paulo'),
    'tv_brasil': ('TVBrasil.br', 'TV BRASIL'),
    'tv_camara': ('', 'TV Camara'),
    'tv_pai_eterno': ('', 'TV Pai Eterno HD'),
    'tv_aparecida': ('', 'TV APARECIDA HD'),
    'novo_tempo': ('', 'TV Novo Tempo'),
    'ge_tv_youtube': ('', 'GE TV HD'),
}

CACHE_KEY = cache.make_key('extra_epg', 2)
ATTEMPT_KEY = cache.make_key('extra_epg_attempt', 2)
REFRESH_SECONDS = 12 * 3600
KEEP_SECONDS = 48 * 3600
RETRY_SECONDS = 3600
LIVE_ACTIONS = (
    'live', 'open_live', 'record_live', 'band_live', 'cultura_live', 'gazeta_live', 'cnn_live', 'sbt_live', 'others_live'
)

TIME_RE = re.compile(r'\s*(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)(\d\d)?\s*(?:([+-])(\d\d):?(\d\d))?')
EMPTY_TITLES = ('', 'no data', 'sem informação', 'sem programação', 'programação não informada')


def programs_for(item_id):
    """Return the stored [start, end, title] entries of a channel, renewing old data in the background."""
    if item_id not in CHANNELS or not kodi.setting_bool('extra_epg', True):
        return []
    guide = cache.get(CACHE_KEY, REFRESH_SECONDS)
    if guide is None:
        _request_refresh()
        guide = cache.get(CACHE_KEY, KEEP_SECONDS) or {}
    return guide.get(item_id) or []


def ensure_fresh():
    """Renew old data right away; only for calls that already run in the background."""
    if kodi.setting_bool('extra_epg', True) and cache.get(CACHE_KEY, REFRESH_SECONDS) is None:
        refresh()


def _request_refresh():
    """Start the download in a separate add-on call, so the channel list never waits for it."""
    if cache.get(ATTEMPT_KEY, RETRY_SECONDS):
        return
    cache.set_value(ATTEMPT_KEY, True)
    xbmc.executebuiltin(f"RunPlugin({kodi.build_url('refresh_extra_epg')})")


def _timestamp(value):
    match = TIME_RE.match(value or '')
    if not match:
        return 0
    year, month, day, hour, minute, second, sign, off_hours, off_minutes = match.groups()
    offset = timedelta(hours=int(off_hours or 0), minutes=int(off_minutes or 0))
    zone = timezone(-offset if sign == '-' else offset)
    moment = datetime(int(year), int(month), int(day), int(hour), int(minute), int(second or 0), tzinfo=zone)
    return int(moment.timestamp())


def _parse(stream, wanted):
    """Read an XMLTV stream piece by piece; return {channel id: entries} for the wanted channels only."""
    now = time.time()
    found = {}
    root = None
    for event, element in ET.iterparse(stream, events=('start', 'end')):
        if root is None:
            root = element
        if event != 'end' or element.tag not in ('programme', 'channel'):
            continue
        if element.tag == 'programme' and element.get('channel') in wanted:
            start, end = _timestamp(element.get('start')), _timestamp(element.get('stop'))
            title = ' '.join((element.findtext('title') or '').split())
            if start < end and end > now and start < now + KEEP_SECONDS and title.casefold() not in EMPTY_TITLES:
                found.setdefault(element.get('channel'), []).append([start, end, title])
        # Drop what was already read: the whole file would take too much memory on a TV box
        root.clear()
    return found


def _download(url, wanted):
    resp = http_client.request(
        'GET', url, headers={'User-Agent': config.DEFAULT_USER_AGENT}, timeout=20, stream=True
    )
    try:
        resp.raise_for_status()
        resp.raw.decode_content = True
        resp.raw.auto_close = False
        stream = io.BufferedReader(resp.raw, 65536)
        if stream.peek(2)[:2] == b'\x1f\x8b':
            stream = gzip.GzipFile(fileobj=stream)
        return _parse(stream, wanted)
    finally:
        resp.close()


def refresh():
    """Download the backup guides and store the schedules of this add-on's channels."""
    is_first = cache.get(CACHE_KEY, KEEP_SECONDS) is None
    guide = {}
    for position, (name, url) in enumerate(SOURCES):
        wanted = {ids[position]: item_id for item_id, ids in CHANNELS.items() if ids[position] and item_id not in guide}
        if not wanted:
            continue
        try:
            found = _download(url, wanted)
        except Exception as exc:
            kodi.log(f'Alternative guide {name} unavailable: {type(exc).__name__}: {exc}')
            continue
        guide.update({wanted[channel]: sorted(entries) for channel, entries in found.items()})
        kodi.log(f'Alternative guide {name}: {len(found)} of {len(wanted)} channels')
    if not guide:
        return
    cache.set_value(CACHE_KEY, guide)
    folder = xbmc.getInfoLabel('Container.FolderPath')
    if is_first and folder in [kodi.build_url(action) for action in LIVE_ACTIONS]:
        kodi.refresh()
