"""Which Globo, Record and Band stations the user wants: by state for all of them, or one by one."""

import re

from resources.lib.core import choice_file, config, kodi
from resources.lib.core.text import sort_key

FILE_NAME = 'station_choices.json'
GLOBO, RECORD, BAND = 'globo', 'record', 'band'
CAPITALS, INTERIOR, OTHERS = 'capitals', 'interior', 'others'
NAMES = {GLOBO: 'Globo', RECORD: 'Record', BAND: 'Band'}
GROUP_LABELS = {CAPITALS: 35409, INTERIOR: 35410, OTHERS: 35345}
# Their São Paulo station is also the national signal
MAIN_STATE = 'SP'
MAIN_GLOBO_CODE = 'SP1'
STATES = {
    'AC': 'Acre', 'AL': 'Alagoas', 'AM': 'Amazonas', 'AP': 'Amapá', 'BA': 'Bahia', 'CE': 'Ceará',
    'DF': 'Distrito Federal', 'ES': 'Espírito Santo', 'GO': 'Goiás', 'MA': 'Maranhão', 'MG': 'Minas Gerais',
    'MS': 'Mato Grosso do Sul', 'MT': 'Mato Grosso', 'PA': 'Pará', 'PB': 'Paraíba', 'PE': 'Pernambuco', 'PI': 'Piauí',
    'PR': 'Paraná', 'RJ': 'Rio de Janeiro', 'RN': 'Rio Grande do Norte', 'RO': 'Rondônia', 'RR': 'Roraima',
    'RS': 'Rio Grande do Sul', 'SC': 'Santa Catarina', 'SE': 'Sergipe', 'SP': 'São Paulo', 'TO': 'Tocantins',
}
# Values of the lists used until 3.0.26, which showed every station or a single one
OLD_ALL = 0


def _stations(provider):
    """Return {group: [(key, name)]} of the stations known for a network."""
    if provider == GLOBO:
        return {
            CAPITALS: [(code, name) for name, code, _, _ in config.AFFILIATES],
            INTERIOR: [(code, name) for name, code, _, _ in config.INTERIOR_AFFILIATES],
        }
    if provider == RECORD:
        from resources.lib.record import live
        return {CAPITALS: live.RECORD_CAPITALS, INTERIOR: live.RECORD_INTERIOR}
    from resources.lib.band import live
    groups = {CAPITALS: [], INTERIOR: []}
    for station in live.BAND_STATIONS:
        groups[INTERIOR if station[0] in live.BAND_INTERIOR_IDS else CAPITALS].append((station[0], station[4]))
    return groups


def _old_globo_choice(groups):
    """Until 3.0.27 Globo showed one capital, every capital or one interior station."""
    interior = kodi.setting_int('globo_interior_affiliate', 0)
    if kodi.setting_bool('enable_interior_affiliates', False) and 0 < interior <= len(groups[INTERIOR]):
        return {CAPITALS: [], INTERIOR: [groups[INTERIOR][interior - 1][0]]}
    position = kodi.setting_int('globo_affiliate', -1)
    if position == OLD_ALL:
        return {INTERIOR: []}
    code = groups[CAPITALS][position - 1][0] if 0 < position <= len(groups[CAPITALS]) else MAIN_GLOBO_CODE
    return {CAPITALS: [code], INTERIOR: []}


def _old_choice(provider):
    groups = _stations(provider)
    if provider == GLOBO:
        return _old_globo_choice(groups)
    if provider == BAND:
        # A single list, in the order of the stations
        position = kodi.setting_int('band_region', OLD_ALL)
        # Band Piauí did not exist then
        keys = [key for group in (CAPITALS, INTERIOR) for key, _ in groups[group] if key != 'band_piaui']
        if not 0 < position <= len(keys):
            return {}
        return {group: [key for key, _ in groups[group] if key == keys[position - 1]] for group in groups}
    choice = {}
    for group, setting in ((CAPITALS, 'record_capital'), (INTERIOR, 'record_interior')):
        position = kodi.setting_int(setting, OLD_ALL)
        if position != OLD_ALL:
            choice[group] = [key for number, (key, _) in enumerate(groups[group], start=1) if number == position]
    return choice


def load(provider):
    """Return {group: chosen keys}; a group that is missing shows everything, also what is added later."""
    saved = choice_file.read(FILE_NAME).get(provider)
    if not isinstance(saved, dict):
        saved = _old_choice(provider)
    if provider == RECORD and OTHERS not in saved and not kodi.setting_bool('record_show_others', True):
        # Until 3.0.27 a setting hid all of them but Record News
        from resources.lib.record import live
        saved = {**saved, OTHERS: [live.RECORD_NEWS_ID]}
    return {group: keys for group, keys in saved.items() if isinstance(keys, list)}


def is_chosen(choice, group, key):
    return group not in choice or key in choice[group]


def get_globo_affiliates():
    """Return the (name, code, latitude, longitude) of the Globo stations to show, never empty."""
    latitude = kodi.setting('custom_affiliate_latitude', '').strip()
    longitude = kodi.setting('custom_affiliate_longitude', '').strip()
    if latitude and longitude:
        return [('Custom', 'CUST', latitude, longitude)]
    choice = load(GLOBO)
    chosen = [
        station
        for group, stations in ((CAPITALS, config.AFFILIATES), (INTERIOR, config.INTERIOR_AFFILIATES))
        for station in stations
        if is_chosen(choice, group, station[1])
    ]
    return chosen or [station for station in config.AFFILIATES if station[1] == MAIN_GLOBO_CODE]


def _save(choices):
    if RECORD in choices:
        # Tells that the old setting no longer counts
        choices = {**choices, RECORD: {OTHERS: None, **choices[RECORD]}}
    choice_file.write(FILE_NAME, {**choice_file.read(FILE_NAME), **choices})


def _set(choice, group, keys, total):
    """Everything marked is kept as "all", so that a station added later also appears."""
    if len(keys) == total:
        choice.pop(group, None)
    else:
        choice[group] = keys


def _options(provider):
    """Return [(group, key, name)] of everything that can be marked."""
    options = [(group, key, name) for group, stations in _stations(provider).items() for key, name in stations]
    if provider == RECORD:
        from resources.lib.record import live
        options += [(OTHERS, key, name) for key, name in live.get_other_channels()]
    return options


def _count(provider, choice):
    return sum(is_chosen(choice, group, key) for group, keys in _stations(provider).items() for key, _ in keys)


def _finish(providers):
    counts = ', '.join(f'{NAMES[provider]} {_count(provider, load(provider))}' for provider in providers)
    kodi.notify(kodi.lang(35400, counts))
    if GLOBO in providers and get_globo_affiliates()[0][1] == 'CUST':
        kodi.ok_dialog('Globo', kodi.lang(35401))
    choice_file.update_lists()


def choose_stations():
    """Mark the stations of one network to show."""
    providers = (GLOBO, RECORD, BAND)
    totals = {provider: sum(map(len, _stations(provider).values())) for provider in providers}
    position = kodi.dialog.select(
        kodi.lang(35249),
        [kodi.lang(35344, NAMES[provider], _count(provider, load(provider)), totals[provider]) for provider in providers],
    )
    if position < 0:
        return
    provider = providers[position]
    choice = load(provider)
    options = _options(provider)
    selected = kodi.dialog.multiselect(
        NAMES[provider],
        [f'{kodi.lang(GROUP_LABELS[group])} - {name}' for group, _, name in options],
        preselect=[index for index, (group, key, _) in enumerate(options) if is_chosen(choice, group, key)],
    )
    if selected is None:
        return
    if not selected:
        kodi.ok_dialog(
            NAMES[provider],
            kodi.lang(35402) if provider == GLOBO else kodi.lang(35403, NAMES[provider]),
        )
        return
    for group in dict.fromkeys(group for group, _, _ in options):
        keys = [options[index][1] for index in selected if options[index][0] == group]
        _set(choice, group, keys, sum(option[0] == group for option in options))
    _save({provider: choice})
    _finish([provider])


def _state(name):
    match = re.search(r'\(([A-Z]{2})\)', name)
    return match.group(1) if match else ''


def _marked_states(networks, choices):
    """States of the stations in use; a network that shows everything says nothing about the region."""
    marked = {
        _state(name)
        for provider, groups in networks.items()
        if any(group in choices[provider] for group in groups)
        for group, stations in groups.items()
        for key, name in stations
        if is_chosen(choices[provider], group, key)
    }
    return marked or set(STATES)


def choose_states():
    """Mark states and choose between capitals only or every city, for the three networks together."""
    networks = {provider: _stations(provider) for provider in (GLOBO, RECORD, BAND)}
    choices = {provider: load(provider) for provider in networks}
    found = {state: dict.fromkeys(networks, 0) for state in STATES}
    for provider, groups in networks.items():
        for stations in groups.values():
            for _, name in stations:
                found[_state(name)][provider] += 1
    marked = _marked_states(networks, choices)
    states = sorted(STATES, key=lambda state: (state != MAIN_STATE, sort_key(STATES[state])))
    labels = [
        f"{STATES[state]} ({', '.join(f'{NAMES[provider]} {count}' for provider, count in found[state].items() if count)})"
        for state in states
    ]
    selected = kodi.dialog.multiselect(
        kodi.lang(35248), labels, preselect=[index for index, state in enumerate(states) if state in marked]
    )
    if selected is None:
        return
    if not selected:
        kodi.ok_dialog(kodi.lang(35248), kodi.lang(35404))
        return
    with_interior = kodi.dialog.select(kodi.lang(35405), [kodi.lang(35406), kodi.lang(35407)])
    if with_interior < 0:
        return
    chosen = {states[index] for index in selected}
    for provider, groups in networks.items():
        # A network without stations in these states keeps the national signal
        local = chosen if any(found[state][provider] for state in chosen) else {MAIN_STATE}
        for group, stations in groups.items():
            keys = [key for key, name in stations if _state(name) in local and (group == CAPITALS or with_interior)]
            _set(choices[provider], group, keys, len(stations))
    _save(choices)
    _finish(list(networks))


def reset():
    if kodi.yesno_dialog(kodi.lang(35408), heading=kodi.lang(35250)):
        _save({GLOBO: {CAPITALS: [MAIN_GLOBO_CODE], INTERIOR: []}, RECORD: {}, BAND: {}})
        _finish([GLOBO, RECORD, BAND])
