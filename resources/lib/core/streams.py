
import time
from urllib.parse import quote, urljoin, urlsplit

from resources.lib.core import config, extra_epg, http_client, kodi
from resources.lib.globo import playback

WIDEVINE_KEY_SYSTEM = 'com.widevine.alpha'
YOUTUBE_LIVE_BADGE = 'THUMBNAIL_OVERLAY_BADGE_STYLE_LIVE'


def _read_playlist(url, headers, timeout):
    """Return (playlist text, final URL after redirects, error) for one HLS playlist."""
    try:
        resp = http_client.request('GET', url, headers=headers, timeout=timeout)
    except Exception as exc:
        kodi.log(f'HLS probe failed for {urlsplit(url).hostname}: {type(exc).__name__}')
        return '', url, kodi.lang(35313)
    if not resp.ok:
        return '', url, f'HTTP {resp.status_code}'
    text = resp.text or ''
    final_url = getattr(resp, 'url', '') or url
    return (text, final_url, '') if '#EXTM3U' in text[:200] else ('', final_url, kodi.lang(35314))


def probe_stream(url, headers=None, timeout=6):
    """Check the HLS playlist and its first quality; return an empty string when the channel is on air."""
    headers = headers or {'User-Agent': config.DEFAULT_USER_AGENT}
    text, final_url, error = _read_playlist(url, headers, timeout)
    if error:
        return error
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        if line.startswith('#EXT-X-STREAM-INF'):
            variant = next((entry for entry in lines[index + 1:] if not entry.startswith('#')), '')
            # Relative addresses follow the server that answered, which may not be the one first requested.
            return _read_playlist(urljoin(final_url, variant), headers, timeout)[2] if variant else ''
    return ''


def probe_dash(url, headers, timeout=8):
    """Check a DASH manifest; return an empty string when the channel is on air."""
    try:
        resp = http_client.request('GET', url, headers=headers, timeout=timeout)
    except Exception as exc:
        kodi.log(f'DASH probe failed for {urlsplit(url).hostname}: {type(exc).__name__}')
        return kodi.lang(35313)
    if not resp.ok:
        return f'HTTP {resp.status_code}'
    return '' if '<MPD' in (resp.text or '') else kodi.lang(35314)


def pick_working_url(urls, timeout=6):
    """Probe candidate HLS URLs in order; return (first URL on air, last error)."""
    error = ''
    for url in urls:
        error = probe_stream(url, timeout=timeout)
        if not error:
            return url, ''
    return None, error


def notify_channel_down(name, reason=''):
    """Tell the user the channel is off air and close Kodi's pending playback request."""
    detail = f' ({reason})' if reason else ''
    kodi.log_warning(f'{name}: stream unavailable{detail}')
    kodi.notify(kodi.lang(35312, name, detail), icon='WARNING', time_ms=6000)
    kodi.resolve_url(kodi.create_list_item(name), succeeded=False)


# How long a program without a published end time is still shown as the current one
UNKNOWN_END_SECONDS = 3600


def _upcoming_programs(programs):
    """Return the programs from the current one on, or [] when none is on air now."""
    now = time.time()
    upcoming = sorted(
        entry for entry in programs or []
        if (entry[1] or entry[0] + UNKNOWN_END_SECONDS) > now and entry[2]
    )
    return upcoming if upcoming and upcoming[0][0] <= now else []


def apply_schedule(item, programs):
    """Show the current and next programs on a live item; programs are (start, end, title) in seconds.

    The backup guide is used when the provider has nothing for the current time, and continues the
    provider's own guide after its last program. The result stays in item['schedule'] for the TV mode.
    """
    official = _upcoming_programs(programs)
    backup = extra_epg.programs_for(item['id'])
    last_end = max((entry[1] or entry[0] + UNKNOWN_END_SECONDS for entry in official), default=0)
    item['schedule'] = official + [entry for entry in backup if entry[0] >= last_end]
    upcoming = official or _upcoming_programs(backup)
    if not upcoming:
        return item

    def clock(timestamp):
        return time.strftime('%H:%M', time.localtime(timestamp))

    start, end, title = upcoming[0][:3]  # a description may follow
    hours = f'{clock(start)} - {clock(end)}' if end else kodi.lang(35431, clock(start))
    lines = [kodi.lang(35429, title, hours)]
    if len(upcoming) > 1:
        lines.append(kodi.lang(35430, upcoming[1][2], clock(upcoming[1][0])))
    meta = item['meta']
    meta['plot'] = '\n'.join(lines + ['', meta.get('plot', '')]).strip()
    item['label'] = f"{item['label']} - {title}"
    # Kodi shows the title, not the label, in episode lists; tvshowtitle keeps the plain channel name.
    meta['title'] = item['label']
    return item


def build_channel_items(channels, play_action, studio):
    """Convert provider channel definitions into Kodi directory items."""
    default_fanart = kodi.fanart_default()
    items = []
    for ch in channels:
        logo = ch.get('logo_url') or (kodi.channel_logo(ch['logo']) if ch.get('logo') else kodi.icon_default())
        items.append(
            {
                'is_playable': True,
                'play_action': play_action,
                'live': True,
                'id': ch['id'],
                'label': f"[B]{ch['name']}[/B]",
                'meta': {
                    'title': ch['name'],
                    'tvshowtitle': ch['name'],
                    'plot': ch.get('plot', ''),
                    'studio': studio,
                    'mediatype': 'episode',
                },
                'art': {
                    'icon': logo,
                    'thumb': logo,
                    'clearlogo': logo,
                    'fanart': default_fanart,
                },
            }
        )
    return items


def play_hls_channel(channels, channel_id, studio, title=''):
    """Resolve and play an open HLS channel using inputstream.adaptive when available."""
    channel = next((c for c in channels if c['id'] == channel_id), None)
    if not channel:
        kodi.notify(kodi.lang(34101), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item(title or studio), succeeded=False)
        return

    stream_url, error = pick_working_url(channel.get('urls') or [])
    if not stream_url:
        notify_channel_down(title or channel['name'], error)
        return

    resolved_title = title or channel['name']
    item = kodi.create_list_item(
        label=resolved_title,
        meta={'title': resolved_title, 'studio': studio},
        art={'icon': kodi.icon_default(), 'fanart': kodi.fanart_default()},
        is_playable=True,
    )
    item.setPath(stream_url)
    item.setContentLookup(False)
    item.setMimeType('application/vnd.apple.mpegurl')

    if kodi.is_inputstream_available():
        stream_headers = f'User-Agent={config.DEFAULT_USER_AGENT}'
        item.setProperty('inputstream', 'inputstream.adaptive')
        item.setProperty('inputstream.adaptive.stream_headers', stream_headers)
        item.setProperty('inputstream.adaptive.manifest_headers', stream_headers)
        playback.apply_fixed_quality(item)

    kodi.log(f'{studio}: playing {channel_id} from {urlsplit(stream_url).hostname}')
    kodi.resolve_url(item, succeeded=True)


def cookies_for_url(cookie_header, url, domains):
    """Return the session cookies only when url belongs to the provider, never for third-party CDNs."""
    host = (urlsplit(url or '').hostname or '').lower()
    if any(host == domain or host.endswith(f'.{domain}') for domain in domains):
        return cookie_header
    return ''


def extract_cookies_for_domain(cookies_text, domain_substr):
    """Extract cookies.txt entries matching domain_substr (string or tuple) into a Cookie header string."""
    pairs = []
    targets = (domain_substr,) if isinstance(domain_substr, str) else tuple(domain_substr or ())
    targets = tuple(target.lower().strip() for target in targets if target)
    for raw_line in (cookies_text or '').splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith('#HttpOnly_'):
            line = line[len('#HttpOnly_'):]
        elif line.startswith('#'):
            continue
        parts = line.split('\t')
        if len(parts) < 7:
            continue
        domain, _, _, _, _, name, value = parts[:7]
        if any(target in domain.lower() for target in targets) and name and value:
            pairs.append(f'{name.strip()}={value.strip()}')
    return '; '.join(pairs)


def read_cookie_expiry(file_path, domain, cookie_name):
    """Return the latest expiry timestamp cookies.txt gives for a cookie, or 0."""
    import xbmcvfs
    fh = xbmcvfs.File(file_path, 'r')
    try:
        content = fh.read()
    finally:
        fh.close()
    latest = 0
    for line in (content or '').splitlines():
        parts = line.strip().split('\t')
        if len(parts) >= 7 and domain in parts[0].lower() and parts[5] == cookie_name:
            try:
                latest = max(latest, int(float(parts[4])))
            except ValueError:
                continue
    return latest


def import_cookies_for_provider(file_path, domain_substr, setting_key):
    """Read a cookies.txt file via xbmcvfs and store the matching Cookie header string."""
    import xbmcvfs
    try:
        fh = xbmcvfs.File(file_path, 'r')
        try:
            content = fh.read()
        finally:
            fh.close()
    except Exception as exc:
        kodi.log(f'Failed reading cookies file {file_path}: {exc}')
        return False, 0

    cookie_header = extract_cookies_for_domain(content, domain_substr)
    if not cookie_header:
        return False, 0

    kodi.set_setting(setting_key, cookie_header)
    count = len([p for p in cookie_header.split(';') if '=' in p])
    return True, count


def play_custom_hls(
    stream_url, title, studio, cookie_header='', referer='', origin='', user_agent='', manifest_config='', local_url=''
):
    """Play a user-provided HLS URL with optional Cookie/Referer/Origin/User-Agent headers via inputstream.adaptive.

    local_url is the same video through the add-on's own server; stream_url, with manifest_config, is used if it fails.
    """
    stream_url = (stream_url or '').strip()
    if not stream_url:
        kodi.notify(kodi.lang(34101), icon='ERROR')
        kodi.resolve_url(kodi.create_list_item(title or studio), succeeded=False)
        return

    ua = user_agent or config.DEFAULT_USER_AGENT
    headers = {'User-Agent': ua}
    if referer:
        headers['Referer'] = referer
    if origin:
        headers['Origin'] = origin
    if cookie_header:
        headers['Cookie'] = cookie_header

    error = probe_stream(local_url, headers, timeout=12) if local_url else 'local server not running'
    if error:
        if local_url:
            kodi.log(f'{studio}: local server failed ({error}); using the direct address')
        error = probe_stream(stream_url, headers)
    else:
        stream_url, manifest_config = local_url, ''
    if error:
        notify_channel_down(title or studio, error)
        return

    item = kodi.create_list_item(
        label=title or studio,
        meta={'title': title or studio, 'studio': studio},
        art={'icon': kodi.icon_default(), 'fanart': kodi.fanart_default()},
        is_playable=True,
    )
    item.setPath(stream_url)
    item.setContentLookup(False)
    item.setMimeType('application/vnd.apple.mpegurl')

    if kodi.is_inputstream_available():
        stream_headers = '&'.join(f'{name}={value}' for name, value in headers.items())
        item.setProperty('inputstream', 'inputstream.adaptive')
        item.setProperty('inputstream.adaptive.stream_headers', stream_headers)
        item.setProperty('inputstream.adaptive.manifest_headers', stream_headers)
        if manifest_config:
            item.setProperty('inputstream.adaptive.manifest_config', manifest_config)
        playback.apply_fixed_quality(item)

    kodi.log(f'{studio}: playing HLS stream')
    kodi.resolve_url(item, succeeded=True)


def is_widevine_ready(studio):
    """Check inputstream.adaptive and the Widevine CDM, offering to install what is missing."""
    if not kodi.is_inputstream_available():
        kodi.ok_dialog(studio, kodi.lang(34103))
        return False
    try:
        import inputstreamhelper
    except ImportError:
        kodi.log(f'{studio}: InputStream Helper not installed; Widevine not checked')
        return True
    return bool(inputstreamhelper.Helper('mpd', drm=WIDEVINE_KEY_SYSTEM).check_inputstream())


def apply_widevine(item, license_url, encoded_headers):
    """Point inputstream.adaptive to the provider's Widevine license server."""
    license_headers = f'{encoded_headers}&Content-Type=application%2Foctet-stream'
    item.setProperty('inputstream.adaptive.license_type', WIDEVINE_KEY_SYSTEM)
    item.setProperty('inputstream.adaptive.license_key', f'{license_url}|{license_headers}|R{{SSM}}|')


def play_widevine_dash(stream_url, license_url, title, studio, referer, origin):
    """Play a live DASH channel protected by Widevine."""
    headers = {'User-Agent': config.DEFAULT_USER_AGENT, 'Referer': referer, 'Origin': origin}
    error = probe_dash(stream_url, headers)
    if error:
        notify_channel_down(title, error)
        return
    if not is_widevine_ready(studio):
        kodi.resolve_url(kodi.create_list_item(title), succeeded=False)
        return

    item = kodi.create_list_item(
        label=title,
        meta={'title': title, 'studio': studio},
        art={'icon': kodi.icon_default(), 'fanart': kodi.fanart_default()},
        is_playable=True,
    )
    item.setPath(stream_url)
    item.setContentLookup(False)
    item.setMimeType('application/dash+xml')
    encoded_headers = '&'.join(f'{name}={quote(value, safe="")}' for name, value in headers.items())
    item.setProperty('inputstream', 'inputstream.adaptive')
    item.setProperty('inputstream.adaptive.stream_headers', encoded_headers)
    item.setProperty('inputstream.adaptive.manifest_headers', encoded_headers)
    playback.apply_fixed_quality(item)
    apply_widevine(item, license_url, encoded_headers)
    kodi.log(f'{studio}: playing Widevine DASH stream')
    kodi.resolve_url(item, succeeded=True)


def _extract_json_after_marker(text, marker):
    import json
    idx = (text or '').find(marker)
    if idx == -1:
        return None
    brace_idx = text.find('{', idx + len(marker))
    if brace_idx == -1:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(text, brace_idx)
        return obj
    except Exception:
        return None


def _collect_live_videos(node, found):
    """Add to found the {video id: title} of the videos that YouTube marks as live in a channel page."""
    if isinstance(node, dict):
        video = node.get('lockupViewModel')
        if isinstance(video, dict) and video.get('contentId') and YOUTUBE_LIVE_BADGE in str(video):
            details = (video.get('metadata') or {}).get('lockupMetadataViewModel') or {}
            found.setdefault(video['contentId'], (details.get('title') or {}).get('content') or '')
        for value in node.values():
            _collect_live_videos(value, found)
    elif isinstance(node, list):
        for item in node:
            _collect_live_videos(item, found)


def find_youtube_channel_live(channel_id):
    """Return (video id, title) of what a YouTube channel has on air, or (None, None).

    A scheduled or recorded video does not count.
    """
    headers = {
        'User-Agent': config.DEFAULT_USER_AGENT,
        'Accept-Language': 'pt-BR,pt;q=0.9',
    }
    cookies = {'CONSENT': 'YES+cb.20230531-04-p0.pt-BR+FX+908'}
    for page in ('live', 'streams'):
        page_url = f'https://www.youtube.com/channel/{channel_id}/{page}'
        try:
            resp = http_client.request('GET', page_url, headers=headers, cookies=cookies, timeout=10)
            if not resp.ok:
                continue
            html = resp.text or ''
            details = (_extract_json_after_marker(html, 'ytInitialPlayerResponse =') or {}).get('videoDetails') or {}
            if details.get('videoId') and details.get('isLive') and not details.get('isUpcoming'):
                return details['videoId'], details.get('title')
            found = {}
            if page == 'streams':
                _collect_live_videos(_extract_json_after_marker(html, 'ytInitialData =') or {}, found)
            if found:
                return next(iter(found.items()))
        except Exception as exc:
            kodi.log_warning(f'YouTube live lookup error ({page_url}): {exc}')
    return None, None


def _select_audio(video_id, preferred, timeout=40):
    """Wait for the video to start and switch to the audio track whose name has the preferred text."""
    import json

    import xbmc

    def rpc(method, **params):
        request = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
        return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get('result') or {}

    player = xbmc.Player()
    deadline = time.time() + timeout
    while time.time() < deadline and not kodi.monitor.waitForAbort(0.5):
        try:
            if video_id not in player.getPlayingFile():
                continue
        except RuntimeError:
            continue
        active = next((entry for entry in rpc('Player.GetActivePlayers') if entry.get('type') == 'video'), None)
        if not active:
            continue
        state = rpc(
            'Player.GetProperties', playerid=active['playerid'], properties=['audiostreams', 'currentaudiostream']
        )
        tracks, current = state.get('audiostreams') or [], state.get('currentaudiostream') or {}
        # An empty current track means the player is still opening the streams
        if not tracks or 'index' not in current:
            continue
        track = next((entry for entry in tracks if preferred in (entry.get('name') or '')), None)
        if track and track['index'] != current['index']:
            player.setAudioStream(track['index'])
            kodi.log(f'Audio track changed to {track.get("name")}')
        return


def play_youtube_video(video_id, title, studio, preferred_audio=''):
    """Delegate YouTube live playback to Kodi's official plugin.video.youtube add-on."""
    import xbmc

    if not video_id:
        kodi.notify(kodi.lang(35324, studio), icon='WARNING')
        kodi.resolve_url(kodi.create_list_item(title or studio), succeeded=False)
        return

    if not xbmc.getCondVisibility('System.HasAddon(plugin.video.youtube)'):
        kodi.ok_dialog(studio, kodi.lang(35325))
        kodi.resolve_url(kodi.create_list_item(title or studio), succeeded=False)
        return

    resolved_title = title or studio
    item = kodi.create_list_item(
        label=resolved_title,
        meta={'title': resolved_title, 'studio': studio},
        art={'icon': kodi.icon_default(), 'fanart': kodi.fanart_default()},
        is_playable=True,
    )
    yt_url = f'plugin://plugin.video.youtube/play/?video_id={video_id}'
    item.setPath(yt_url)
    kodi.log(f'{studio}: playback handed to the YouTube add-on (video {video_id})')
    kodi.resolve_url(item, succeeded=True)
    if preferred_audio:
        _select_audio(video_id, preferred_audio)
