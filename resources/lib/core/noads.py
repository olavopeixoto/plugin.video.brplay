"""NoADS: tells which parts of a video are advertisements and which addresses only track the viewer."""

import json
import os
import re
import sqlite3
import time
from urllib.parse import urlsplit

from resources.lib.core import kodi

OFF, ADS, TRACKERS, BOTH = range(4)
RULES_FILE = os.path.join(kodi.ADDON_PATH, 'resources', 'noads_rules.json')
LIST_FILE = os.path.join(kodi.DATA_PATH, 'noads_list.db')
MAX_LIST_BYTES = 12 * 1024 * 1024
LIST_SECONDS = 24 * 3600

_DOMAIN = r'(?:[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?\.)+[a-z][a-z0-9-]*[a-z0-9]'
DOMAIN_RE = re.compile(_DOMAIN)
HOSTS_RE = re.compile(rf'(?:0\.0\.0\.0|127\.0\.0\.1|::1?)\s+({_DOMAIN})(?:\s|$)')
ADBLOCK_RE = re.compile(rf'(@@)?\|\|({_DOMAIN})(\^|/[^$]*)?(?:\$(.*))?')
# Options that do not limit the rule to some sites or kinds of page
PLAIN_OPTIONS = {'third-party', '3p', 'all', 'important', 'media', 'xmlhttprequest', 'xhr'}

_rules = None


def mode():
    return kodi.setting_int('noads_mode', OFF)


def cuts_ads():
    return mode() in (ADS, BOTH)


def blocks_trackers():
    return mode() in (TRACKERS, BOTH)


def rules():
    global _rules
    if _rules is None:
        with open(RULES_FILE, encoding='utf-8') as handle:
            _rules = json.load(handle)
    return _rules


def _parents(host):
    """The host and the domains above it: a.b.com -> a.b.com, b.com."""
    parts = host.lower().split('.')
    return ['.'.join(parts[index:]) for index in range(len(parts) - 1)]


def _is_in(host, domains):
    return any(name in domains for name in _parents(host))


# --- The list chosen by the user ---------------------------------------------------------------

def parse_list(text):
    """Read a hosts file, a list of domains or an adblock list; return {(kind, domain, path)}.

    Rules about page elements, scripts or some sites only make no sense for video, and are left out.
    """
    found = set()
    for raw in text.splitlines():
        line = raw.strip().lower()
        if not line or line[0] in '!#[':
            continue
        match = HOSTS_RE.match(line)
        if match:
            found.add(('block', match.group(1), ''))
            continue
        match = ADBLOCK_RE.fullmatch(line)
        if match:
            allow, domain, path, options = match.groups()
            if options and not set(options.split(',')) <= PLAIN_OPTIONS:
                continue
            path = '' if path in (None, '^', '/', '/*', '/^') else path.rstrip('*^')
            if '*' in path or '^' in path:
                continue
            found.add(('allow' if allow else 'block', domain, path))
            continue
        domain = re.split(r'\s+#', line)[0]
        if DOMAIN_RE.fullmatch(domain):
            found.add(('block', domain, ''))
    return found


def save_list(url, entries):
    kodi.ensure_data_dir()
    temporary = f'{LIST_FILE}.tmp'
    if os.path.exists(temporary):
        os.remove(temporary)
    connection = sqlite3.connect(temporary)
    try:
        connection.execute('CREATE TABLE info (url TEXT, updated REAL, total INTEGER)')
        connection.execute('CREATE TABLE rule (domain TEXT, kind TEXT, path TEXT)')
        connection.execute('INSERT INTO info VALUES (?, ?, ?)', (url, time.time(), len(entries)))
        connection.executemany('INSERT INTO rule VALUES (?, ?, ?)', ((d, k, p) for k, d, p in entries))
        connection.execute('CREATE INDEX by_domain ON rule (domain)')
        connection.commit()
    finally:
        connection.close()
    os.replace(temporary, LIST_FILE)


def _query(sql, values=()):
    if not os.path.exists(LIST_FILE):
        return []
    try:
        connection = sqlite3.connect(LIST_FILE, timeout=2)
        try:
            return connection.execute(sql, values).fetchall()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        kodi.log(f'NoADS: unreadable list: {exc}')
        return []


def list_info():
    """Return (address, time of the last update, number of rules), or None without a list."""
    found = _query('SELECT url, updated, total FROM info')
    return found[0] if found else None


def remove_list():
    if os.path.exists(LIST_FILE):
        os.remove(LIST_FILE)


def _list_rules(host):
    names = _parents(host)
    if not names:
        return []
    marks = ','.join('?' * len(names))
    return _query(f'SELECT kind, path FROM rule WHERE domain IN ({marks})', names)


def _is_listed(url, found, is_essential):
    parts = urlsplit(url.lower())
    path = f'{parts.path}?{parts.query}' if parts.query else parts.path
    hits = {kind for kind, prefix in found if path.startswith(prefix) and (prefix or kind == 'allow' or not is_essential)}
    return 'block' in hits and 'allow' not in hits


# --- Decisions ---------------------------------------------------------------------------------

def is_tracker(url):
    """Whether a request of the add-on only serves to measure the viewer."""
    host = (urlsplit(url).hostname or '').lower()
    if not host:
        return False
    if _is_in(host, rules()['trackers']):
        return True
    return _is_listed(url, _list_rules(host), _is_in(host, rules()['essential']))


def sbt_original(channel_id):
    """Address of a +SBT channel before advertisements are added to it, or an empty string."""
    return rules()['sbt'].get(channel_id, '') if cuts_ads() else ''


def uses_record_original(ssai):
    """Whether a RecordPlus channel also opens at the address it has before advertisements are added."""
    return cuts_ads() and (ssai.get('delivery') or {}).get('mode') in rules()['record']['delivery']


def mark_ads(segments):
    """Return one boolean for each part of a Pluto TV film or episode: True for what is not the film."""
    rule = rules()['pluto']
    by_host = {}
    marks = []
    for segment in segments:
        ad = any(text in segment.url for text in rule['ad'])
        if not ad:
            host = (urlsplit(segment.url).hostname or '').lower()
            if host not in by_host:
                by_host[host] = (_list_rules(host), _is_in(host, rules()['essential']))
            found, is_essential = by_host[host]
            ad = bool(found) and _is_listed(segment.url, found, is_essential)
        marks.append(ad)

    # Pluto TV's own announcements come next to the advertisements, as short clips that are not the film
    clip_re = re.compile(rule['clip'])
    clips = []
    totals = {}
    for segment, ad in zip(segments, marks):
        match = None if ad else clip_re.search(segment.url)
        clips.append(match.group(1) if match else '')
        if clips[-1]:
            totals[clips[-1]] = totals.get(clips[-1], 0) + segment.duration
    film = max(totals, key=totals.get, default='')
    original = list(marks)
    start = 0
    while start < len(segments):
        end = start
        while end < len(segments) and clips[end] == clips[start] and original[end] == original[start]:
            end += 1
        if clips[start] and clips[start] != film and totals[clips[start]] <= rule['promo_max_seconds']:
            if (start and original[start - 1]) or (end < len(segments) and original[end]):
                marks[start:end] = [True] * (end - start)
        start = end
    # A rule that takes away most of the video is a wrong rule
    if sum(s.duration for s, ad in zip(segments, marks) if ad) * 2 > sum(s.duration for s in segments):
        kodi.log('NoADS: cut above the safety limit; video left unchanged')
        return [False] * len(segments)
    return marks
