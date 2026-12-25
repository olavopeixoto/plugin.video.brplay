
import sys
from urllib.parse import parse_qsl

from resources.lib import main
from resources.lib.core import kodi

if __name__ == '__main__':
    try:
        raw_query = sys.argv[2][1:] if len(sys.argv) > 2 and sys.argv[2].startswith('?') else ''
        params = dict(parse_qsl(raw_query, keep_blank_values=False))
        main.run(params)
    except Exception as exc:
        kodi.log_exception(exc)
        kodi.notify(kodi.lang(34100), icon='ERROR', time_ms=6000)
