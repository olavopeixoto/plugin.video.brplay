"""HLS playlists as text: read, cut and written again. Nothing here depends on Kodi."""

import bisect
import calendar
import copy
import re
import time
from urllib.parse import urljoin

URI_RE = re.compile(r'URI="([^"]+)"')
DATE_RE = re.compile(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?Z')
HEADER_TAGS = ('#EXTM3U', '#EXT-X-VERSION', '#EXT-X-TARGETDURATION', '#EXT-X-PLAYLIST-TYPE')
NO_KEY = '#EXT-X-KEY:METHOD=NONE'


class Segment:
    __slots__ = ('url', 'duration', 'number', 'period', 'key', 'map', 'date', 'tags')

    def __init__(self, url, duration, number, period, key, init_map, date, tags):
        self.url = url
        self.duration = duration
        self.number = number  # position in the whole transmission
        self.period = period  # how many discontinuities came before it
        self.key = key
        self.map = init_map
        self.date = date
        self.tags = tags


def _absolute(line, base):
    return URI_RE.sub(lambda match: f'URI="{urljoin(base, match.group(1))}"', line)


def _number(line):
    match = re.search(r':\s*(\d+)', line)
    return int(match.group(1)) if match else 0


def parse(text, base):
    """Return (header lines, segments, ended) of a media playlist, with every address made absolute."""
    if not text.lstrip('\ufeff \r\n').startswith('#EXTM3U'):
        raise ValueError('not a playlist')
    header, segments, ended = [], [], False
    number = period = 0
    key = init_map = date = ''
    tags, duration = [], 0.0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if not line.startswith('#'):
            segments.append(Segment(urljoin(base, line), duration, number, period, key, init_map, date, tags))
            number += 1
            date, tags, duration = '', [], 0.0
        elif line.startswith('#EXTINF'):
            match = re.search(r'[\d.]+', line)
            duration = float(match.group()) if match else 0.0
            tags.append(line)
        elif line.startswith('#EXT-X-MEDIA-SEQUENCE'):
            number = _number(line)
        elif line.startswith('#EXT-X-DISCONTINUITY-SEQUENCE'):
            period = _number(line)
        elif line == '#EXT-X-DISCONTINUITY':
            period += 1
        elif line.startswith('#EXT-X-KEY'):
            key = _absolute(line, base)
        elif line.startswith('#EXT-X-MAP'):
            init_map = _absolute(line, base)
        elif line.startswith('#EXT-X-PROGRAM-DATE-TIME'):
            date = line
        elif line == '#EXT-X-ENDLIST':
            ended = True
        elif line.startswith(HEADER_TAGS):
            header.append(line)
        elif line.startswith('#EXT-X-BYTERANGE'):
            tags.append(line)
    return header, segments, ended


def build(header, segments, ended, with_dates=True):
    """Write a media playlist; segments keep the numbers they carry."""
    first = segments[0]
    lines = list(header)
    lines.append(f'#EXT-X-DISCONTINUITY-SEQUENCE:{first.period}')
    lines.append(f'#EXT-X-MEDIA-SEQUENCE:{first.number}')
    period, key, init_map = first.period, '', ''
    for segment in segments:
        if segment.period != period:
            lines.append('#EXT-X-DISCONTINUITY')
            period = segment.period
        if with_dates and segment.date:
            lines.append(segment.date)
        if segment.key != key:
            lines.append(segment.key or NO_KEY)
            key = segment.key
        if segment.map != init_map and segment.map:
            lines.append(segment.map)
            init_map = segment.map
        lines.extend(segment.tags)
        lines.append(segment.url)
    if ended:
        lines.append('#EXT-X-ENDLIST')
    return '\n'.join(lines) + '\n'


def rewrite_master(text, base, to_local):
    """Send the playlists named by a master playlist through to_local(address, kind)."""
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith('#EXT-X-MEDIA:'):
            kind = 'audio' if 'TYPE=AUDIO' in line else 'text'
            name = re.search(r'NAME="([^"]*)"', line)
            kind = f'{kind}-{name.group(1)}' if name else kind
            address = URI_RE.search(line)
            if address:
                local = to_local(urljoin(base, address.group(1)), kind)
                line = f'{line[:address.start()]}URI="{local}"{line[address.end():]}'
        elif line and not line.startswith('#'):
            line = to_local(urljoin(base, line), 'video')
        lines.append(line)
    return '\n'.join(lines) + '\n'


def cut(segments, is_ad):
    """Remove the segments marked by is_ad (a list of booleans) and renumber what is left."""
    kept, period, previous = [], -1, None
    for segment, ad in zip(segments, is_ad):
        if ad:
            continue
        if previous is None or segment.period != previous:
            period += 1
            previous = segment.period
        if 'METHOD=AES-128' in segment.key and 'IV=' not in segment.key:
            # Without an IV the player takes the number of the part, which is about to change
            segment.key += f',IV=0x{segment.number:032x}'
        segment.period = period
        segment.number = len(kept)
        kept.append(segment)
    return kept


def _milliseconds(line):
    """Read #EXT-X-PROGRAM-DATE-TIME; return 0 when it is missing or odd."""
    match = DATE_RE.search(line)
    if not match:
        return 0
    seconds = calendar.timegm(time.strptime(match.group(1), '%Y-%m-%dT%H:%M:%S'))
    return seconds * 1000 + int((match.group(2) or '0')[:3].ljust(3, '0'))


def _date_line(moment):
    text = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(moment // 1000))
    return f'#EXT-X-PROGRAM-DATE-TIME:{text}.{moment % 1000:03d}Z'


class Clock:
    """What the lists of one session share: the moments, in milliseconds, where parts begin and end.

    inputstream.adaptive adds up the parts of a period in each list, and only leaves the period when sound and picture
    end at the very same moment; otherwise it waits forever. Pluto TV's lists disagree by some milliseconds and do not
    begin together, so all of them take their moments, and the first one, from here.
    """

    NEAR = 250

    def __init__(self):
        self.moments = []
        self.fixed = set()
        self.origin = 0
        self.windows = {}  # kind of list: the windows of its qualities

    def _near(self, moment):
        index = bisect.bisect_left(self.moments, moment)
        near = [m for m in self.moments[max(0, index - 1):index + 1] if abs(m - moment) <= self.NEAR]
        return min(near, key=lambda m: abs(m - moment), default=None)

    def snap(self, moment):
        known = self._near(moment)
        if known is not None:
            return known
        bisect.insort(self.moments, moment)
        return moment

    def fix(self, moment):
        """Register the start of a period as the broadcaster gives it; the first list to tell it decides."""
        known = self._near(moment)
        if known in self.fixed:
            return known
        if known != moment:
            if known is not None:
                self.moments.remove(known)
            bisect.insort(self.moments, moment)
        self.fixed.add(moment)
        return moment

    def forget(self, before):
        del self.moments[:bisect.bisect_left(self.moments, before)]
        self.fixed = {moment for moment in self.fixed if moment >= before}


class LiveWindow:
    """A live playlist that keeps what the broadcaster already dropped.

    Pluto TV lists only five parts, so an advertisement leaves the list while the player still shows it, and
    inputstream.adaptive then loses its place. Numbers are the broadcaster's own, equal in every quality.
    """

    KEEP = 15 * 60 * 1000
    SLACK = 5 * 60 * 1000
    # Parts left out of the first list of a session, because the next ones, read later, may not have them
    SPARE = 2

    def __init__(self, clock=None, kind=''):
        self.clock = clock or Clock()
        self.kind = kind
        self.header = []
        self.segments = {}
        self.moments = {}  # number: [start, end]
        self.ended = False

    def add(self, text, base):
        header, segments, ended = parse(text, base)
        if not segments:
            return
        self.header, self.ended = header, ended
        first = segments[0].number
        if self.segments and first > max(self.segments) + 1:
            # Too long without asking: parts are missing, so what came before is of no use
            self.segments.clear()
            self.moments.clear()
        is_new = not self.segments
        if is_new:
            self._borrow(first)
        for segment in segments:
            if segment.number not in self.segments:
                self._place(segment)
        if is_new:
            self._join()
        self._trim()

    def _borrow(self, first):
        """Start a quality chosen later with the parts that another one already has: same scenes, other sharpness."""
        for other in self.clock.windows.get(self.kind, ()):
            if other is not self and first in other.segments:
                for number, segment in other.segments.items():
                    if number < first:
                        self.segments[number] = copy.copy(segment)
                        self.moments[number] = list(other.moments[number])
                return

    def _join(self):
        siblings = self.clock.windows.setdefault(self.kind, [])
        if self not in siblings:
            siblings.append(self)
        numbers = sorted(self.segments)
        if not self.clock.origin:
            self.clock.origin = self.moments[numbers[min(self.SPARE, max(0, len(numbers) - 3))]][0]
        else:
            self.clock.origin = max(self.clock.origin, self.moments[numbers[0]][0])

    def _trim(self):
        end = max(moment[1] for moment in self.moments.values())
        if end - self.clock.origin > self.KEEP + self.SLACK:
            self.clock.origin = min(moment[0] for moment in self.moments.values() if moment[0] >= end - self.KEEP)
            self.clock.forget(self.clock.origin)
        for number in [number for number, moment in self.moments.items() if moment[0] < self.clock.origin]:
            if len(self.segments) > 1:
                del self.segments[number]
                del self.moments[number]

    def _place(self, segment):
        previous = self.segments.get(segment.number - 1)
        date = _milliseconds(segment.date)
        if previous is None:
            start = self.clock.snap(date or int(time.time() * 1000))
        elif previous.period != segment.period and date:
            start = self.clock.fix(date)
            before = self.moments[previous.number]
            if before[0] < start and abs(start - before[1]) < 2000:
                before[1] = start
        else:
            start = self.moments[previous.number][1]
        end = self.clock.snap(start + round(segment.duration * 1000))
        if end <= start:
            end = start + max(1, round(segment.duration * 1000))
        self.segments[segment.number] = segment
        self.moments[segment.number] = [start, end]

    def text(self):
        ordered = [self.segments[number] for number in sorted(self.segments)]
        if not ordered:
            return ''
        period = None
        for segment in ordered:
            start, end = self.moments[segment.number]
            segment.date = _date_line(start) if segment.period != period else ''
            period = segment.period
            # The last digit keeps the player from rounding 5.013 down to 5012 milliseconds
            segment.tags = [
                f'#EXTINF:{(end - start) / 1000:.3f}1,' if tag.startswith('#EXTINF') else tag for tag in segment.tags
            ]
        return build(self.header, ordered, self.ended)
