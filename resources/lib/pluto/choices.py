"""Which Pluto TV groups and channels the user wants to see."""

from resources.lib.core import choice_file, kodi

FILE_NAME = 'pluto_choices.json'


def load():
    """Return {'groups': chosen group ids, 'hidden': hidden channel ids}; no groups means all of them."""
    data = choice_file.read(FILE_NAME)
    return {key: data[key] if isinstance(data.get(key), list) else [] for key in ('groups', 'hidden')}


def _save(choices):
    choice_file.write(FILE_NAME, choices)


def in_groups(lineup, choices):
    return [group for group in lineup if not choices['groups'] or group['id'] in choices['groups']]


def apply(lineup):
    """Keep only the chosen groups and channels; a group without channels left disappears."""
    choices = load()
    hidden = set(choices['hidden'])
    result = []
    for group in in_groups(lineup, choices):
        channels = [channel for channel in group['channels'] if channel['id'] not in hidden]
        if channels:
            result.append({**group, 'channels': channels})
    return result


def _get_full_lineup():
    from resources.lib.pluto import live
    lineup = live.get_lineup()
    if not lineup:
        kodi.notify(kodi.lang(35311, 'Pluto TV'), icon='WARNING')
    return lineup


def _finish(lineup):
    """Tell the result and bring the lists and the TV mode up to date."""
    visible = apply(lineup)
    total = sum(len(group['channels']) for group in visible)
    kodi.notify(kodi.lang(35341, 'Pluto TV', total, len(visible)))
    choice_file.update_lists()


def choose_groups():
    lineup = _get_full_lineup()
    if not lineup:
        return
    choices = load()
    chosen = {group['id'] for group in in_groups(lineup, choices)}
    selected = kodi.dialog.multiselect(
        kodi.lang(35254),
        [f"{group['name']} ({len(group['channels'])})" for group in lineup],
        preselect=[index for index, group in enumerate(lineup) if group['id'] in chosen],
    )
    if selected is None:
        return
    if not selected:
        kodi.ok_dialog('Pluto TV', kodi.lang(35342))
        return
    # With every group marked, the ones Pluto creates later also appear
    choices['groups'] = [] if len(selected) == len(lineup) else [lineup[index]['id'] for index in selected]
    _save(choices)
    _finish(lineup)


def choose_channels():
    """Pick a group, then unmark the channels to hide; repeats until the user goes back."""
    lineup = _get_full_lineup()
    if not lineup:
        return
    changed = False
    position = 0
    while True:
        choices = load()
        hidden = set(choices['hidden'])
        groups = in_groups(lineup, choices)
        labels = []
        for group in groups:
            total = len(group['channels'])
            shown = sum(channel['id'] not in hidden for channel in group['channels'])
            labels.append(kodi.lang(35344, group['name'], shown, total))
        position = kodi.dialog.select(kodi.lang(35255), labels, preselect=max(position, 0))
        if position < 0:
            break
        channels = groups[position]['channels']
        selected = kodi.dialog.multiselect(
            groups[position]['name'],
            [channel['name'] for channel in channels],
            preselect=[index for index, channel in enumerate(channels) if channel['id'] not in hidden],
        )
        if selected is None:
            continue
        for index, channel in enumerate(channels):
            (hidden.discard if index in selected else hidden.add)(channel['id'])
        if hidden != set(choices['hidden']):
            choices['hidden'] = sorted(hidden)
            _save(choices)
            changed = True
    if changed:
        _finish(lineup)


def show_all():
    if kodi.yesno_dialog(kodi.lang(35343), heading='Pluto TV'):
        _save({'groups': [], 'hidden': []})
        lineup = _get_full_lineup()
        if lineup:
            _finish(lineup)
