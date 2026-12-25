
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from resources.lib.core import kodi, noads

_SESSIONS = {}


class BlockedAddress(requests.exceptions.RequestException):
    """NoADS refused an address that only measures the viewer."""


def get_session(retry_failures=True):
    if retry_failures not in _SESSIONS:
        session = requests.Session()
        retry = Retry(
            total=2,
            backoff_factor=0.4,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(['GET', 'POST', 'HEAD']),
        )
        adapter = HTTPAdapter(max_retries=retry if retry_failures else 0, pool_connections=10, pool_maxsize=10)
        session.mount('https://', adapter)
        session.mount('http://', adapter)
        _SESSIONS[retry_failures] = session
    return _SESSIONS[retry_failures]


def request(method, url, timeout=15, use_proxy=True, retry=True, allow_trackers=False, **kwargs):
    """Send a request; use retry=False when sending it twice would do harm."""
    is_local = url.startswith('http://127.0.0.1:')
    if not allow_trackers and not is_local and noads.blocks_trackers() and noads.is_tracker(url):
        kodi.log(f'NoADS: tracker blocked: {url}')
        raise BlockedAddress('tracker blocked by NoADS')
    session = get_session(retry)
    if use_proxy and not is_local and 'proxies' not in kwargs:
        proxies = kodi.get_proxy_dict()
        if proxies:
            kwargs['proxies'] = proxies
    kodi.log(f'HTTP {method.upper()} {url}')
    return session.request(method, url, timeout=timeout, **kwargs)
