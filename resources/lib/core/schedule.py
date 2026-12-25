
import html
import re
from datetime import datetime, timedelta, timezone

from resources.lib.core import cache, config, http_client, kodi

# The broadcasters publish their schedules in Brasília time, whatever the device time zone is
BRASILIA = timezone(timedelta(hours=-3))
CACHE_SECONDS = 6 * 3600


def now_in_brasilia():
    return datetime.now(BRASILIA)


def clean_text(fragment):
    """Strip tags and entities from an HTML fragment."""
    text = html.unescape(re.sub(r'<[^>]+>', ' ', fragment or ''))
    return re.sub(r'\s+', ' ', text).strip()


def with_ends(starts):
    """Turn [(start, title), ...] into [start, end, title] entries, each ending when the next one begins."""
    ends = [clock for clock, _ in starts[1:]] + ['']
    return [[clock, end, title] for (clock, title), end in zip(starts, ends)]


def load_week(name, url, parse):
    """Download and parse a weekly schedule page: {weekday (0 = Monday): [[start, end, title], ...]}."""
    key = cache.make_key('open_channel_week', name, 1)
    week = cache.get(key, CACHE_SECONDS)
    if not week:
        try:
            resp = http_client.request(
                'GET', url, headers={'User-Agent': config.DEFAULT_USER_AGENT}, timeout=8
            )
            week = {str(day): entries for day, entries in parse(resp.text).items()} if resp.ok else {}
            kodi.log(f'{name}: schedule HTTP {resp.status_code}, {len(week)} day(s)')
        except Exception as exc:
            kodi.log(f'{name}: schedule unavailable: {exc}')
            week = {}
        if week:
            cache.set_value(key, week)
    return {int(day): entries for day, entries in week.items()}


def _at(day, clock):
    hours, minutes = clock.split(':')
    return day + timedelta(hours=int(hours), minutes=int(minutes))


def programs_around_now(week):
    """Turn a weekly schedule into (start, end, title) timestamps from yesterday to tomorrow.

    A day may run past midnight; an entry without an end time gets 0 as its end.
    """
    today = now_in_brasilia().replace(hour=0, minute=0, second=0, microsecond=0)
    programs = []
    for offset in (-1, 0, 1):
        day = today + timedelta(days=offset)
        previous = None
        for start_clock, end_clock, title in week.get(day.weekday()) or []:
            start = _at(day, start_clock)
            if previous and start < previous:
                day += timedelta(days=1)
                start = _at(day, start_clock)
            previous = start
            end = _at(day, end_clock) if end_clock else None
            if end and end <= start:
                end += timedelta(days=1)
            programs.append((int(start.timestamp()), int(end.timestamp()) if end else 0, title))
    return programs
