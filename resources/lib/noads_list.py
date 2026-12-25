"""The extra block list of NoADS: a raw address, usually from GitHub, chosen by the user."""

import re
import time

from resources.lib.core import http_client, kodi, noads

GITHUB_PAGE_RE = re.compile(r'https://github\.com/([^/]+/[^/]+)/(?:blob|raw)/(.+)')


def raw_address(address):
    """Accept the address of the file's page on GitHub too; return '' for what is not https."""
    address = (address or '').strip()
    match = GITHUB_PAGE_RE.fullmatch(address)
    if match:
        address = f'https://raw.githubusercontent.com/{match.group(1)}/{match.group(2)}'
    return address if re.fullmatch(r'https://[^\s/]+/\S+', address) else ''


def download(address):
    """Fetch and store the list; return how many rules it has. The previous list stays if this fails."""
    with http_client.request('GET', address, timeout=20, stream=True, allow_trackers=True) as resp:
        resp.raise_for_status()
        data = bytearray()
        for chunk in resp.iter_content(65536):
            data += chunk
            if len(data) > noads.MAX_LIST_BYTES:
                raise ValueError(kodi.lang(35352))
    entries = noads.parse_list(data.decode('utf-8', 'replace'))
    if not entries:
        raise ValueError(kodi.lang(35353))
    noads.save_list(address, entries)
    return len(entries)


def _download_and_tell(address):
    try:
        total = download(address)
    except Exception as exc:
        kodi.log(f'NoADS: list not downloaded: {type(exc).__name__}: {exc}')
        reason = str(exc) if type(exc) is ValueError else kodi.lang(35276)
        kodi.ok_dialog('NoADS', f'{kodi.lang(35275)}\n{reason}')
        return
    kodi.notify(kodi.lang(35274, total), heading='NoADS')


def choose():
    info = noads.list_info()
    options = [('new', kodi.lang(35271))]
    heading = 'NoADS'
    if info:
        address, updated, total = info
        heading = f"{kodi.lang(35274, total)} ({time.strftime('%d/%m/%Y %H:%M', time.localtime(updated))})"
        options += [('update', kodi.lang(35272)), ('remove', kodi.lang(35273))]
    chosen = kodi.dialog.select(heading, [label for _, label in options])
    if chosen < 0:
        return
    action = options[chosen][0]
    if action == 'remove':
        noads.remove_list()
        kodi.notify(kodi.lang(35277), heading='NoADS')
    elif action == 'update':
        _download_and_tell(address)
    else:
        typed = kodi.prompt_input(kodi.lang(35278), default=info[0] if info else 'https://raw.githubusercontent.com/')
        if not typed:
            return
        address = raw_address(typed)
        if address:
            _download_and_tell(address)
        else:
            kodi.ok_dialog('NoADS', kodi.lang(35279))


def refresh():
    """Called by the service: renew the list once a day; a failure is only logged."""
    info = noads.list_info()
    if noads.mode() == noads.OFF or not info or time.time() - info[1] < noads.LIST_SECONDS:
        return
    try:
        download(info[0])
    except Exception as exc:
        kodi.log(f'NoADS: list not updated: {type(exc).__name__}: {exc}')
