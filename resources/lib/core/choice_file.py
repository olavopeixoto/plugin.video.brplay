"""What the user picks in the add-on's own selection screens, one small JSON file per subject.

Not kept in the settings: Kodi throws away what a script saves there when the settings window, from
where these screens open, is closed with Cancel.
"""

import json
import os

import xbmc

from resources.lib.core import kodi


def read(name):
    try:
        with open(os.path.join(kodi.DATA_PATH, name), encoding='utf-8') as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            return data
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        pass
    kodi.log_warning(f'{name}: unreadable file; default choices used')
    return {}


def write(name, data):
    kodi.ensure_data_dir()
    path = os.path.join(kodi.DATA_PATH, name)
    with open(f'{path}.tmp', 'w', encoding='utf-8') as handle:
        json.dump(data, handle)
    os.replace(f'{path}.tmp', path)


def update_lists():
    """Bring the open list and the TV mode up to date with a new choice."""
    if kodi.setting_bool('tv_mode', False):
        xbmc.executebuiltin(f"RunPlugin({kodi.build_url('tv_export')})")
    kodi.refresh()
