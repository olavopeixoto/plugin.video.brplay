"""Settings that decide which channels each provider lists; light enough for the background service.

The choices made in the selection screens are in files of their own (stations.py, pluto/choices.py)."""

CHANNEL_SETTINGS = {
    'globo': (
        'globoplay_tenant',
        'custom_affiliate_latitude',
        'custom_affiliate_longitude',
        'enable_paid_channels',
        'ignore_channel_authorization',
    ),
    'enable_cultura': ('enable_cultura',),
    'enable_sbt': ('enable_sbt',),
    'enable_band': ('enable_band',),
    'enable_record': ('enable_record',),
    'enable_gazeta': ('enable_gazeta',),
    'enable_cnn': ('enable_cnn',),
    'enable_others': ('enable_others',),
    'enable_radios': ('enable_radios', 'radio_tv_mode'),
    'enable_pluto': ('enable_pluto', 'pluto_tv_mode', 'pluto_order', 'pluto_tv_first_number', 'pluto_tv_single_group'),
}


def read(get_setting):
    """Return {provider: [setting values]} using the given function to read each setting."""
    return {provider: [get_setting(key) for key in keys] for provider, keys in CHANNEL_SETTINGS.items()}
