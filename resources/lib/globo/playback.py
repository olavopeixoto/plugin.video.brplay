
import threading
import uuid
from urllib.parse import urlparse

import xbmc

from resources.lib.core import config, http_client, kodi
from resources.lib.globo import auth

# Map settings.xml video_quality -> (label_res, max_resolution_token, max_bandwidth_bps)
_QUALITY_PROFILES = {
    1: ('2160p', '4K', 0),
    2: ('1080p', '1080p', 6500000),
    3: ('720p', '720p', 3500000),
    4: ('480p', '480p', 1600000),
}


def apply_fixed_quality(list_item):
    """Apply user-selected resolution ceiling for inputstream.adaptive (Kodi 20/21+)."""
    mode = kodi.setting_int('video_quality', 0)
    if mode == 0:
        max_token = '4K' if kodi.setting_bool('enable_4k', True) else '1080p'
        list_item.setProperty('inputstream.adaptive.stream_selection_type', 'adaptive')
        list_item.setProperty('inputstream.adaptive.chooser_resolution_max', max_token)
        list_item.setProperty('inputstream.adaptive.chooser_resolution_secure_max', max_token)
        return
    profile = _QUALITY_PROFILES.get(mode)
    if not profile:
        return
    label_res, res_token, max_bw = profile
    list_item.setProperty('inputstream.adaptive.stream_selection_type', 'fixed-res')
    list_item.setProperty('inputstream.adaptive.chooser_resolution_max', res_token)
    list_item.setProperty('inputstream.adaptive.chooser_resolution_secure_max', res_token)
    if max_bw > 0:
        list_item.setProperty('inputstream.adaptive.chooser_bandwidth_max', str(max_bw))
    kodi.log(f'Applied fixed quality cap: {label_res} (max_bw={max_bw})')


def _select_player_types():
    quality_mode = kodi.setting_int('video_quality', 0)
    enable_4k = quality_mode == 1 or (quality_mode == 0 and kodi.setting_bool('enable_4k', True))
    enable_hdr = kodi.setting_bool('enable_hdr', True) and quality_mode in (0, 1)
    players = []
    if enable_4k and enable_hdr:
        players.extend(['androidtv_hdr', 'mirakulo_8k_hdr'])
    elif enable_4k:
        players.append('androidtv_sdr')
    players.extend(['androidtv', 'desktop'])
    return players


def create_video_session(video_id, lat=None, lon=None):
    """Fetch playback session from modern Globo v4 video-session API."""
    glbid = auth.get_glbid()
    headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Origin': config.GLOBOPLAY_HOME_URL.rstrip('/'),
        'Referer': config.GLOBOPLAY_HOME_URL,
    }
    if glbid:
        headers['Authorization'] = f'Bearer {glbid}'

    last_error = None
    for player_type in _select_player_types():
        payload = {
            'player_type': player_type,
            'video_id': str(video_id),
            'quality': 'max',
            'content_protection': 'widevine',
            'vsid': str(uuid.uuid4()),
            'consumption': 'streaming',
            'capabilities': {'low_latency': True},
            'tz': '-03:00',
            'version': 1,
        }
        if lat and lon:
            payload['lat'] = str(lat)
            payload['long'] = str(lon)

        try:
            response = http_client.request(
                'POST',
                config.VIDEO_SESSION_URL,
                json=payload,
                headers=headers,
            )
            data = response.json()
        except Exception as exc:
            kodi.log_warning(f'video-session ({player_type}) failed for {video_id}: {exc}')
            last_error = kodi.lang(35311, 'Globoplay')
            continue

        if response.ok and data.get('sources'):
            return _parse_session_response(video_id, data, player_type)

        last_error = data.get('message') or data.get('code') or f'HTTP {response.status_code}'
        kodi.log(f'video-session ({player_type}) failed for {video_id}: {last_error}')

    return {'id': str(video_id), 'error': last_error or kodi.lang(34101)}


def _parse_session_response(video_id, data, player_type):
    sources = data.get('sources') or []
    prefer_dash = kodi.setting_bool('prefer_dash', False)
    metadata = data.get('metadata') or {}
    resource = data.get('resource') or {}
    drm_enabled = bool(
        resource.get('drm_protection_enabled') or metadata.get('encrypted')
    )

    selected = sources[0]
    # Kodi inputstream.adaptive handles Widevine DRM reliably over DASH (.mpd)
    if prefer_dash or drm_enabled:
        for src in sources:
            src_url = src.get('url') or src.get('url_template') or ''
            if '.mpd' in src_url.lower():
                selected = src
                break

    stream_url = selected.get('url') or selected.get('url_template')
    protection = resource.get('content_protection') or {}
    license_url = (protection.get('server') or '').replace(
        config.DEVICE_ID_PLACEHOLDER, config.DEFAULT_DEVICE_ID
    )

    subtitles = []
    text_tracks = selected.get('text') or {}
    if isinstance(text_tracks, dict):
        for track_group in ('caption', 'subtitle'):
            entries = text_tracks.get(track_group) or []
            if isinstance(entries, dict):
                entries = [entries]
            for entry in entries:
                srt_url = (entry.get('srt') or {}).get('url') or entry.get('url')
                if srt_url:
                    subtitles.append(srt_url)

    return {
        'id': str(video_id),
        'title': metadata.get('title') or '',
        'program_id': metadata.get('program_id'),
        'channel': metadata.get('channel') or '',
        'subscriber_only': bool(metadata.get('subscriber_only')),
        'player_type': player_type,
        'url': stream_url,
        'encrypted': drm_enabled,
        'drm_scheme': 'com.widevine.alpha' if drm_enabled else None,
        'license_url': license_url if drm_enabled else None,
        'subtitles': subtitles,
    }


class GloboPlayer(xbmc.Player):
    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()
        self.is_live = False
        self.video_id = None
        self.program_id = None

    def onPlayBackStopped(self):
        self._stop_event.set()

    def onPlayBackEnded(self):
        self._stop_event.set()

    def play(self, video_id, is_live=False, lat=None, lon=None, title='', art=None):
        self.is_live = is_live
        self.video_id = str(video_id)

        session = create_video_session(video_id, lat=lat, lon=lon)
        if not session or session.get('error') or not session.get('url'):
            error_msg = (session or {}).get('error') or kodi.lang(34101)
            kodi.notify(error_msg, icon='ERROR')
            kodi.resolve_url(kodi.create_list_item(title or 'Globoplay'), succeeded=False)
            return

        if session['encrypted'] and not kodi.is_inputstream_available():
            kodi.ok_dialog(kodi.addon_info('name'), kodi.lang(34103))
            kodi.resolve_url(kodi.create_list_item(title or 'Globoplay'), succeeded=False)
            return

        stream_url = session['url']
        parsed = urlparse(stream_url)
        path_lower = parsed.path.lower()
        is_dash = path_lower.endswith('.mpd')
        is_hls = path_lower.endswith('.m3u8')

        if session['encrypted']:
            try:
                import inputstreamhelper
                helper = inputstreamhelper.Helper(
                    'mpd' if is_dash else 'hls',
                    drm=session['drm_scheme'],
                )
                if not helper.check_inputstream():
                    kodi.resolve_url(kodi.create_list_item(title or 'Globoplay'), succeeded=False)
                    return
            except ImportError:
                import os

                import xbmcvfs
                cdm_path = os.path.join(xbmcvfs.translatePath('special://home/cdm/'), 'widevinecdm.dll')
                if not os.path.isfile(cdm_path):
                    kodi.ok_dialog(kodi.addon_info('name'), kodi.lang(35326))
                    kodi.resolve_url(kodi.create_list_item(title or 'Globoplay'), succeeded=False)
                    return

        resolved_title = title or session.get('title') or 'Globoplay'
        item = kodi.create_list_item(
            label=resolved_title,
            meta={'title': resolved_title},
            art=art,
            is_playable=True,
        )
        item.setPath(stream_url)
        item.setContentLookup(False)

        stream_headers = f'User-Agent={config.STREAM_USER_AGENT}'
        if kodi.is_inputstream_available() and (is_dash or is_hls):
            item.setProperty('inputstream', 'inputstream.adaptive')
            item.setProperty('inputstream.adaptive.stream_headers', stream_headers)
            item.setProperty('inputstream.adaptive.manifest_headers', stream_headers)
            apply_fixed_quality(item)
            if is_dash:
                item.setMimeType('application/dash+xml')
                if is_live:
                    item.setProperty('inputstream.adaptive.manifest_update_parameter', 'full')
            else:
                item.setMimeType('application/vnd.apple.mpegurl')

            if session['encrypted'] and session.get('license_url'):
                item.setProperty('inputstream.adaptive.license_type', session['drm_scheme'])
                item.setProperty(
                    'inputstream.adaptive.license_key',
                    f"{session['license_url']}|{stream_headers}|R{{SSM}}|",
                )
        elif is_hls:
            item.setMimeType('application/vnd.apple.mpegurl')
        elif is_dash:
            item.setMimeType('application/dash+xml')

        kodi.log(
            f'Play {video_id} ({session.get("player_type")}): '
            f'dash={is_dash} hls={is_hls} drm={session["encrypted"]} '
            f'license={bool(session.get("license_url"))}'
        )

        if session.get('subtitles'):
            item.setSubtitles(session['subtitles'])

        self.program_id = session.get('program_id')
        self._stop_event.clear()
        kodi.resolve_url(item, succeeded=True)

        if not kodi.setting_bool('save_watch_history', False) or self.is_live:
            return

        glbid = auth.get_glbid(allow_login=False)
        if not glbid:
            return

        last_reported = 0.0
        while not self._stop_event.is_set() and not kodi.monitor.abortRequested():
            if self.isPlaying():
                try:
                    current = self.getTime()
                    total = self.getTotalTime()
                    if current - last_reported >= 15 or (last_reported == 0.0 and current > 2):
                        last_reported = current
                        ratio = (current / total) if total > 0 else 0.0
                        _save_watch_history(
                            glbid,
                            self.program_id,
                            self.video_id,
                            int(current * 1000),
                            fully_watched=(0.9 <= ratio <= 1.0),
                        )
                except Exception as exc:
                    kodi.log(f'History tracking error: {exc}')
            kodi.sleep(1000)


def _save_watch_history(glbid, program_id, video_id, ms_watched, fully_watched=False):
    try:
        http_client.request(
            'POST',
            config.WATCH_HISTORY_URL,
            cookies={'GLBID': glbid},
            headers={
                'Content-Type': 'application/x-www-form-urlencoded',
                'User-Agent': config.STREAM_USER_AGENT,
            },
            data={
                'resource_id': video_id,
                'milliseconds_watched': ms_watched,
                'program_id': program_id or '',
                'fully_watched': str(fully_watched).lower(),
            },
        )
    except Exception as exc:
        kodi.log(f'Failed to save watch history: {exc}')
