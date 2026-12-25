
import time

import xbmc

from resources.lib.core import kodi
from resources.lib.sbt import auth

START_TIMEOUT_SECONDS = 60
POST_INTERVAL_SECONDS = 60
MIN_POSITION_SECONDS = 10


def _build_entry(video, show, position, duration):
    """Build the same Continue Watching record the +SBT web player sends (times in milliseconds)."""
    fields = video.get('custom_fields') or {}
    show_fields = show.get('custom_fields') or {}
    entry = {
        'backgroundImage': show_fields.get('hero_image') or fields.get('hero_image') or video.get('poster'),
        'cardImage': show_fields.get('horizontal_card') or fields.get('horizontal_card') or video.get('thumbnail'),
        'contentType': fields.get('content_type'),
        'duration': int(round(duration * 1000)),
        'episodeId': str(video.get('id') or ''),
        'episodeName': video.get('name'),
        'parentalRating': fields.get('parental_rating') or 'L',
        'seasonId': fields.get('season_reference_id'),
        'shortDescriptionEpisode': video.get('description') or 'N/A',
        'shortDescriptionTitle': show.get('description') or 'N/A',
        'stoppedAt': int(round(position * 1000)),
        'titleId': str(show.get('id') or video.get('id') or ''),
        'titleName': show.get('name') or video.get('name') or 'N/A',
    }
    return {key: value for key, value in entry.items() if value not in (None, '')}


def _same_file(player, stream_url):
    try:
        return player.getPlayingFile().split('|')[0] == stream_url.split('|')[0]
    except RuntimeError:
        return False


def track(video, stream_url, load_show):
    """Follow the video that was just resolved and send its position to the active +SBT profile."""
    if not auth.can_sync_progress():
        return

    monitor = xbmc.Monitor()
    player = xbmc.Player()
    deadline = time.time() + START_TIMEOUT_SECONDS
    while not _same_file(player, stream_url):
        if time.time() > deadline or monitor.waitForAbort(1):
            return

    show = load_show() or video
    position = duration = 0
    sent_position = 0
    last_post = time.time()
    while _same_file(player, stream_url):
        try:
            position = player.getTime()
            duration = player.getTotalTime() or duration
        except RuntimeError:
            break
        due = time.time() - last_post >= POST_INTERVAL_SECONDS
        if due and duration > 0 and position >= MIN_POSITION_SECONDS and abs(position - sent_position) > 1:
            last_post = time.time()
            if auth.save_continue_watching(_build_entry(video, show, position, duration)):
                sent_position = position
        if monitor.waitForAbort(1):
            break

    if duration > 0 and position >= MIN_POSITION_SECONDS and abs(position - sent_position) > 1:
        ok = auth.save_continue_watching(_build_entry(video, show, position, duration))
        kodi.log(f'+SBT: final playback position sent: {ok}')
