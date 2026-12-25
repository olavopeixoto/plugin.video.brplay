"""Keep the TV mode channel list and guide up to date, the +SBT login alive and Pluto TV on air."""

import json
import re
import time

import xbmc
import xbmcaddon
from resources.lib import tv_choices
from resources.lib.core import kodi, stream_server

ADDON_ID = 'plugin.video.brplay'
START_DELAY_SECONDS = 15
# RecordPlus publishes only about four hours of schedule at a time
INTERVAL_SECONDS = 2 * 3600
# How often to ask for the +SBT login renewal, which itself happens at most once a day
LOGIN_INTERVAL_SECONDS = 6 * 3600
LOGIN_START_DELAY_SECONDS = 60
# How soon a change in the settings reaches the TV mode
CHECK_SECONDS = 1
# Address of a Pluto TV live channel, whose ad breaks can make the player think the signal ended
PLUTO_LIVE_RE = re.compile(
    r'(?:pluto\.tv/.*/hls/channel|127\.0\.0\.1:\d+/[\w-]+/live)/([0-9a-f]{24})/(?:master\.m3u8\?c=([a-z]{2})&)?'
)
# Waits, in seconds, before each new attempt; together they last longer than a commercial break
REOPEN_DELAYS = (0, 0, 5, 15, 30, 60, 60)
# A channel that stayed on air this long starts again from the first wait
STEADY_SECONDS = 180
NOADS_INTERVAL_SECONDS = 6 * 3600
NOADS_START_DELAY_SECONDS = 90


class SettingsMonitor(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.settings_changed = False

    def onSettingsChanged(self):
        self.settings_changed = True


class PlutoPlayer(xbmc.Player):
    """Open a Pluto TV channel again when it ends by itself; stopping it by hand is respected."""

    def __init__(self):
        super().__init__()
        self.target = None
        self.pending = None
        self.attempts = 0
        self.reopen_at = 0
        self.started_at = 0

    def onPlayBackStarted(self):
        # The channel may end before the first picture, when it is opened next to an ad break
        self._remember()

    def onAVStarted(self):
        self._remember()

    def _remember(self):
        self.target = self.pending = None
        self.started_at = time.monotonic()
        try:
            match = PLUTO_LIVE_RE.search(self.getPlayingFile())
        except RuntimeError:
            return
        if not match:
            return
        request = {'jsonrpc': '2.0', 'id': 1, 'method': 'Player.GetItem', 'params': {'playerid': 1}}
        item = (json.loads(xbmc.executeJSONRPC(json.dumps(request))).get('result') or {}).get('item') or {}
        if item.get('type') == 'channel' and item.get('id'):
            self.target = {'channelid': item['id']}
        else:
            country = f'{match.group(2)}:' if match.group(2) else ''
            self.target = {'file': f'plugin://{ADDON_ID}/?action=play_pluto&id={country}{match.group(1)}'}

    def onPlayBackEnded(self):
        if not self.target:
            return
        now = time.monotonic()
        if now - self.started_at > STEADY_SECONDS:
            self.attempts = 0
        if self.attempts < len(REOPEN_DELAYS):
            self.reopen_at = now + REOPEN_DELAYS[self.attempts]
            self.pending = self.target
        self.target = None

    def onPlayBackStopped(self):
        self.pending = self.target = None
        self.attempts = 0

    onPlayBackError = onPlayBackStopped

    def reopen(self):
        """Called by the service loop; waits longer each time and gives up when the channel keeps ending."""
        if self.isPlaying():
            self.pending = None
            return
        if time.monotonic() < self.reopen_at:
            return
        target, self.pending = self.pending, None
        if not target:
            return
        self.attempts += 1
        request = {'jsonrpc': '2.0', 'id': 1, 'method': 'Player.Open', 'params': {'item': target}}
        xbmc.executeJSONRPC(json.dumps(request))


def _read_choices():
    return tv_choices.read(xbmcaddon.Addon(ADDON_ID).getSetting)


def run():
    monitor = SettingsMonitor()
    try:
        server = stream_server.start()
    except OSError as exc:
        kodi.log_warning(f'Local server not started: {exc}')
        server = None
    player = PlutoPlayer()
    choices = _read_choices()
    next_update = time.monotonic() + START_DELAY_SECONDS
    next_login = time.monotonic() + LOGIN_START_DELAY_SECONDS
    next_noads = time.monotonic() + NOADS_START_DELAY_SECONDS
    while not monitor.waitForAbort(CHECK_SECONDS):
        if player.pending:
            player.reopen()
        if monitor.settings_changed:
            monitor.settings_changed = False
            # The add-on also saves its own settings (sessions, tokens); only the channel choices matter
            current = _read_choices()
            if current != choices:
                choices = current
                next_update = 0
        if time.monotonic() >= next_login:
            next_login = time.monotonic() + LOGIN_INTERVAL_SECONDS
            if xbmcaddon.Addon(ADDON_ID).getSetting('enable_sbt') != 'false':
                xbmc.executebuiltin(f'RunPlugin(plugin://{ADDON_ID}/?action=sbt_keep_alive)')
        if time.monotonic() >= next_noads:
            next_noads = time.monotonic() + NOADS_INTERVAL_SECONDS
            if xbmcaddon.Addon(ADDON_ID).getSetting('noads_mode') not in ('', '0'):
                xbmc.executebuiltin(f'RunPlugin(plugin://{ADDON_ID}/?action=noads_refresh)')
        if time.monotonic() < next_update:
            continue
        next_update = time.monotonic() + INTERVAL_SECONDS
        if xbmcaddon.Addon(ADDON_ID).getSetting('tv_mode') == 'true':
            xbmc.executebuiltin(f'RunPlugin(plugin://{ADDON_ID}/?action=tv_export)')
    if server:
        stream_server.stop(server)


if __name__ == '__main__':
    run()
