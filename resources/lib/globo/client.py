
import re

from resources.lib.core import cache, config, http_client, kodi
from resources.lib.globo import auth


def get_tenant():
    tenant_idx = kodi.setting_int('globoplay_tenant', 1)
    mapping = {
        1: config.Tenants.GLOBO_PLAY,
        2: config.Tenants.GLOBO_PLAY,  # legacy fallback for removed Brazil (Beta)
        3: config.Tenants.GLOBO_PLAY_US,
        4: config.Tenants.GLOBO_PLAY_PT,
        5: config.Tenants.GLOBO_PLAY_EU,
    }
    if tenant_idx in mapping:
        return mapping[tenant_idx]
    return discover_tenant()


def discover_tenant():
    cache_key = cache.make_key('globo', 'tenant')
    cached = cache.get(cache_key, max_age_seconds=24 * 3600)
    if cached:
        return cached
    try:
        response = http_client.request(
            'GET',
            config.GLOBOPLAY_HOME_URL,
            headers={'User-Agent': config.DEFAULT_USER_AGENT},
        )
        if response.ok:
            match = re.search(r'tenant:\s*"([^"]+)"', response.text)
            if match:
                tenant = match.group(1)
                cache.set_value(cache_key, tenant)
                return tenant
    except Exception as exc:
        kodi.log(f'Tenant discovery failed: {exc}')
    return config.Tenants.GLOBO_PLAY


def _build_headers(tenant):
    token, user_id = auth.get_token_and_user_id()
    headers = {
        'Accept': '*/*',
        'Content-Type': 'application/json',
        'Referer': config.GLOBOPLAY_HOME_URL,
        'Origin': config.GLOBOPLAY_HOME_URL.rstrip('/'),
        'User-Agent': config.DEFAULT_USER_AGENT,
        'x-tenant-id': tenant,
        'x-client-version': config.CLIENT_VERSION,
        'x-device-id': 'desktop',
        'x-platform-id': 'web',
    }
    if token:
        headers['authorization'] = token
    if user_id:
        headers['x-user-id'] = user_id
    return headers


def graphql(query, variables=None, operation_name=None, cache_seconds=1800, force_refresh=False):
    """Execute a GraphQL POST query against cloud-jarvis with domain fallback and JSON cache."""
    variables = variables or {}
    tenant = get_tenant()
    cache_key = cache.make_key('gql', tenant, operation_name or '', query, variables)

    if not force_refresh and cache_seconds > 0:
        cached = cache.get(cache_key, max_age_seconds=cache_seconds)
        if cached is not None:
            return cached

    primary_domain = kodi.setting('globo_api_domain', config.DEFAULT_GRAPHQL_DOMAIN)
    domains = [primary_domain] + [d for d in config.FALLBACK_GRAPHQL_DOMAINS if d != primary_domain]

    body = {'query': query, 'variables': variables}
    if operation_name:
        body['operationName'] = operation_name

    headers = _build_headers(tenant)
    use_proxy = tenant == config.Tenants.GLOBO_PLAY

    last_error = None
    for domain in domains:
        url = f'https://{domain}/graphql'
        try:
            response = http_client.request(
                'POST',
                url,
                json=body,
                headers=headers,
                use_proxy=use_proxy,
            )
            if response.status_code >= 500:
                last_error = f'HTTP {response.status_code} from {domain}'
                continue
            response.raise_for_status()
            payload = response.json()
            if payload.get('errors'):
                kodi.log(f'GraphQL errors from {domain}: {payload["errors"]}')
                if not payload.get('data'):
                    last_error = str(payload['errors'])
                    continue
            if cache_seconds > 0:
                cache.set_value(cache_key, payload)
            return payload
        except Exception as exc:
            last_error = f'{domain}: {exc}'
            kodi.log(f'GraphQL request failed ({last_error})')

    kodi.log_error(f'All GraphQL endpoints failed: {last_error}')
    return {'data': {}}
