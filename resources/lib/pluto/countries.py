"""Pluto TV channels of other countries, each one enabled separately in the settings.

Pluto TV selects the country by the address of the connection. For these channels only, the session is opened
with an address of the chosen country; the lists and videos follow the session.
"""

from resources.lib.core import kodi

# Country name (string id) and an address of a provider of the country
COUNTRIES = {
    'de': (35450, '91.64.0.1'),
    'ar': (35451, '181.0.0.1'),
    'ca': (35452, '99.224.0.1'),
    'cl': (35453, '200.27.0.1'),
    'dk': (35454, '80.160.0.1'),
    'es': (35455, '80.58.61.250'),
    'us': (34165, '73.0.0.1'),
    'fr': (35456, '90.0.0.1'),
    'it': (35457, '79.0.0.1'),
    'mx': (35458, '189.203.0.1'),
    'no': (35459, '84.208.0.1'),
    'gb': (35460, '81.2.69.142'),
    'se': (35461, '81.224.0.1'),
}


def enabled():
    """Codes of the countries the user enabled; none by default."""
    return [code for code in COUNTRIES if kodi.setting_bool(f'pluto_country_{code}', False)]


def headers(country):
    return {'X-Forwarded-For': COUNTRIES[country][1]} if country else {}


def get_items():
    return [
        {
            'action': 'pluto_live',
            'params': {'country': code, 'title': name},
            'label': name,
            'art': {'thumb': kodi.media('live.png'), 'fanart': kodi.fanart_default()},
        }
        for code, name in ((code, kodi.lang(COUNTRIES[code][0])) for code in enabled())
    ]
