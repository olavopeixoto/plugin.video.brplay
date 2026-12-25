"""Small server, seen only by this device, that hands the player playlists changed by the add-on.

Only the text of the playlists passes here; the player gets the video straight from the service.
"""

import os
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import xbmcgui

from resources.lib.core import config, http_client, kodi, noads, playlist

HOME_WINDOW = 10000
ADDRESS_PROPERTY = 'brplay.stream_server'
LIVE, FILM = 'live', 'film'
PATH_RE = re.compile(r'/([\w-]+)/(live|film)/([0-9a-f]{24})/(master|media)\.m3u8')
MANIFEST_RE = re.compile(r'/([\w-]+)/manifest/[0-9a-f]+\.mpd')
MANIFEST_FILE = os.path.join(kodi.DATA_PATH, 'manifest.mpd')
PLUTO_HEADERS = {
    'User-Agent': config.DEFAULT_USER_AGENT,
    'Referer': 'https://pluto.tv/',
    'Origin': 'https://pluto.tv',
}
IDLE_SECONDS = 10 * 60
# How long the last playlist still serves when Pluto TV does not answer
STALE_SECONDS = 45


def local_url(kind, item_id, url, country=''):
    """Address of a playlist in the server of the running service, or '' when it is not running.

    The country is only for the service, which reads it when it has to open the channel again.
    """
    base = xbmcgui.Window(HOME_WINDOW).getProperty(ADDRESS_PROPERTY)
    origin = f'c={country}&' if country else ''
    return f'{base}/{kind}/{item_id}/master.m3u8?{origin}u={quote(url, safe="")}' if base else ''


def publish_manifest(text):
    """Keep a DASH manifest for the player; return its address, or '' when the server is not running."""
    base = xbmcgui.Window(HOME_WINDOW).getProperty(ADDRESS_PROPERTY)
    if not base:
        return ''
    kodi.ensure_data_dir()
    with open(f'{MANIFEST_FILE}.tmp', 'w', encoding='utf-8') as handle:
        handle.write(text)
    os.replace(f'{MANIFEST_FILE}.tmp', MANIFEST_FILE)
    return f'{base}/manifest/{secrets.token_hex(4)}.mpd'


def _is_pluto(url):
    parts = urlsplit(url)
    host = parts.hostname or ''
    return parts.scheme == 'https' and any(host == name or host.endswith(f'.{name}') for name in ('pluto.tv', 'plutotv.net'))


class _Channel:
    def __init__(self, clock, lock, name):
        self.lock = lock
        self.window = playlist.LiveWindow(clock, name)
        self.used = self.answered = time.monotonic()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 30

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            text = self._answer()
        except Exception as exc:
            kodi.log(f'Local server: {type(exc).__name__}')
            text = None
        body = (text or '').encode('utf-8')
        try:
            self.send_response(200 if text else 502)
            is_dash = urlsplit(self.path).path.endswith('.mpd')
            self.send_header('Content-Type', 'application/dash+xml' if is_dash else 'application/vnd.apple.mpegurl')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)
        except OSError:
            self.close_connection = True

    def _answer(self):
        parts = urlsplit(self.path)
        manifest = MANIFEST_RE.fullmatch(parts.path)
        if manifest and manifest.group(1) == self.server.secret:
            with open(MANIFEST_FILE, encoding='utf-8') as handle:
                return handle.read()
        match = PATH_RE.fullmatch(parts.path)
        query = parse_qs(parts.query)
        url = (query.get('u') or [''])[0]
        if not match or match.group(1) != self.server.secret or not _is_pluto(url):
            return None
        kind, item_id, level = match.groups()[1:]
        if level == 'master':
            text, base = self._download(url)
            prefix = f'{self.server.address}/{kind}/{item_id}/media.m3u8?s={secrets.token_hex(4)}&u='
            return playlist.rewrite_master(
                text, base, lambda address, name: f"{prefix}{quote(address, safe='')}&k={quote(name, safe='')}"
            )
        return self._live(url, (query.get('s') or [''])[0], (query.get('k') or [''])[0]) if kind == LIVE else self._film(url)

    @staticmethod
    def _download(url):
        resp = http_client.request('GET', url, headers=PLUTO_HEADERS, timeout=10)
        resp.raise_for_status()
        resp.encoding = 'utf-8'  # guessing it takes long on a whole film
        if '#EXTM3U' not in resp.text[:200]:
            raise ValueError('not a playlist')
        return resp.text, resp.url

    def _film(self, url):
        text, base = self._download(url)
        try:
            header, segments, ended = playlist.parse(text, base)
            kept = playlist.cut(segments, noads.mark_ads(segments))
            kodi.log(f'NoADS: {len(segments) - len(kept)} of {len(segments)} segments removed')
            return playlist.build(header, kept, ended, with_dates=False)
        except Exception as exc:
            # Better with advertisements than without the film
            kodi.log(f'NoADS: video left unchanged: {type(exc).__name__}: {exc}')
            return playlist.rewrite_master(text, base, lambda address, _: address)

    def _live(self, url, session, name):
        channel = self.server.channel(url, session, name)
        # One list at a time: the ones of a session share the clock
        with channel.lock:
            now = time.monotonic()
            channel.used = now
            try:
                channel.window.add(*self._download(url))
                channel.answered = now
            except Exception as exc:
                kodi.log(f'Pluto TV: playlist not refreshed: {type(exc).__name__}')
                if now - channel.answered > STALE_SECONDS:
                    raise
            return channel.window.text()


class StreamServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(('127.0.0.1', 0), _Handler)
        self.secret = secrets.token_urlsafe(12)
        self.address = f'http://127.0.0.1:{self.server_address[1]}/{self.secret}'
        self._channels = {}
        self._sessions = {}
        self._lock = threading.Lock()

    def handle_error(self, request, client_address):
        pass  # the player closes connections as it likes

    def channel(self, url, session, name):
        now = time.monotonic()
        with self._lock:
            for key in [key for key, item in self._channels.items() if now - item.used > IDLE_SECONDS]:
                del self._channels[key]
            for key in self._sessions.keys() - {name for name, _ in self._channels} - {session}:
                del self._sessions[key]
            clock, lock = self._sessions.setdefault(session, (playlist.Clock(), threading.Lock()))
            key = (session, url)
            if key not in self._channels:
                self._channels[key] = _Channel(clock, lock, name)
            return self._channels[key]


def start():
    server = StreamServer()
    threading.Thread(target=server.serve_forever, name='brplay-streams', daemon=True).start()
    xbmcgui.Window(HOME_WINDOW).setProperty(ADDRESS_PROPERTY, server.address)
    return server


def stop(server):
    xbmcgui.Window(HOME_WINDOW).clearProperty(ADDRESS_PROPERTY)
    server.shutdown()
    server.server_close()
