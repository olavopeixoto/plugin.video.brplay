
from resources.lib.band import site
from resources.lib.core import kodi, streams


def get_video_items(page=1):
    items = []
    for video in site.get_videos(page):
        items.append(
            {
                'is_playable': True,
                'play_action': 'play_band_video',
                'id': video['path'],
                'label': video['title'],
                'meta': {
                    'title': video['title'],
                    'plot': video['category'],
                    'studio': 'Band',
                    'mediatype': 'video',
                },
                'art': {
                    'icon': video['thumb'] or kodi.icon_default(),
                    'thumb': video['thumb'] or kodi.icon_default(),
                    'fanart': kodi.fanart_default(),
                },
            }
        )
    if items and page < site.VIDEOS_LAST_PAGE:
        items.append(
            {
                'action': 'band_videos',
                'params': {'page': page + 1},
                'label': kodi.lang(34136),
                'art': {'thumb': kodi.media('ondemand.png'), 'fanart': kodi.fanart_default()},
            }
        )
    if not items:
        kodi.notify(kodi.lang(35320, 'Band'), icon='WARNING')
    return items


def play_video(path, title=''):
    name = title or 'Band'
    stream_url, error = site.resolve_video(path)
    if not stream_url:
        kodi.log_warning(f'Band: video unavailable ({error})')
        kodi.notify(kodi.lang(35321, 'Band'), icon='WARNING', time_ms=6000)
        kodi.resolve_url(kodi.create_list_item(name), succeeded=False)
        return
    streams.play_custom_hls(stream_url, name, 'Band', referer=site.SITE_REFERER, origin=site.SITE_URL)
