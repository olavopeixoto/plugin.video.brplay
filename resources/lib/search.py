"""One search for every catalog."""

from concurrent.futures import ThreadPoolExecutor

from resources.lib.core import kodi


def _globo(query):
    from resources.lib.globo import vod
    return vod.search(query)


def _sbt(query):
    from resources.lib.sbt import vod
    return vod.search(query)


def _pluto(query):
    from resources.lib.pluto import vod
    return vod.search(query)


def _hbo(query):
    from resources.lib.hbo import catalog
    return catalog.search(query)


# Name, setting that turns it off, function and the action that opens its results
CATALOGS = (
    ('Globoplay', '', _globo, 'search'),
    ('+SBT', 'enable_sbt', _sbt, 'sbt_search'),
    ('Pluto TV', 'enable_pluto', _pluto, 'pluto_search'),
    ('HBO Max', 'enable_hbo', _hbo, 'hbo_search'),
)


def _has_results(search, name, query):
    try:
        return bool(search(query))
    except Exception as exc:
        kodi.log(f'Search in {name} failed: {type(exc).__name__}: {exc}')
        return False


def search_all(query):
    """Return one folder for each catalog that found something."""
    catalogs = [entry for entry in CATALOGS if not entry[1] or kodi.setting_bool(entry[1], entry[1] != 'enable_hbo')]
    with ThreadPoolExecutor(max_workers=len(catalogs)) as executor:
        found = list(executor.map(lambda entry: _has_results(entry[2], entry[0], query), catalogs))
    return [
        {
            'action': action,
            'params': {'q': query},
            'label': f'{name}: {query}',
            'art': {'thumb': kodi.media('search.png'), 'fanart': kodi.fanart_default()},
        }
        for (name, _, _, action), has_results in zip(catalogs, found)
        if has_results
    ]
