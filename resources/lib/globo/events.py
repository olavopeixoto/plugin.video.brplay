"""Live videos of events, which Globoplay shows only while they last and leaves out of its list of channels."""

import re

from resources.lib.globo import client

CACHE_SECONDS = 300
# The service refuses a question about too many ids
IDS_PER_QUESTION = 15
SAFE_ID = re.compile(r'[\w-]+')
LIVE_OFFER = re.compile('BROADCAST|EVENT')
LIVE_HIGHLIGHTS = ('LIVE', 'SIMULCAST')

SHOWN = """
query Shown {
  home: page(id: "home", filter: {subscriptionType: LOGGED_IN, type: HOME}) { ...Items }
  sports: page(id: "esportes", filter: {subscriptionType: LOGGED_IN, type: CATEGORIES}) { ...Items }
}
fragment Items on Page {
  offerItems {
    ... on PageOffer { componentType offerId }
    ... on PageHighlight { highlightId }
  }
  premiumHighlights { resources { highlightId } }
}
"""
OFFER = """localizedOffer(id: "%s", affiliateCode: "SP1") {
  ... on LocalizedOffer { paginatedItems(page: 1, perPage: 60) { resources {
    ... on Broadcast { mediaId }
    ... on MusicFestival { associatedBroadcasts(affiliateCode: "SP1") { mediaId } }
  } } }
}"""
HIGHLIGHT = 'genericHighlight(id: "%s") { ... on Highlight { contentType contentId } }'
BROADCAST = """broadcast(mediaId: "%s", filtersInput: {affiliateCode: "SP1"}) {
  mediaId imageOnAir(scale: X1080) geofencing
  media { serviceId liveThumbnail headline availableFor }
  channel { id name logo(format: PNG) }
  epgByDate(date: "{date}") { entries {
    name metadata description startTime endTime durationInMinutes liveBroadcast tags contentRating
  } }
}"""
VIDEO = 'video(id: "%s") { id kind serviceId availableFor headline }'


def _ask(name, question, ids):
    """Ask the same about several ids at once."""
    ids = [item for item in dict.fromkeys(ids) if item and SAFE_ID.fullmatch(item)]
    answers = []
    for first in range(0, len(ids), IDS_PER_QUESTION):
        part = ids[first:first + IDS_PER_QUESTION]
        fields = ' '.join(f"a{index}: {question.replace('%s', item)}" for index, item in enumerate(part))
        payload = client.graphql(f'query {name} {{ {fields} }}', operation_name=name, cache_seconds=CACHE_SECONDS)
        data = payload.get('data') or {}
        answers += [data[f'a{index}'] for index in range(len(part)) if data.get(f'a{index}')]
    return answers


def _offer_media_ids(offers):
    """A festival has one live video for each stage."""
    ids = []
    for offer in offers:
        for resource in (offer.get('paginatedItems') or {}).get('resources') or []:
            for entry in (resource, *(resource.get('associatedBroadcasts') or [])):
                if entry.get('mediaId'):
                    ids.append(entry['mediaId'])
    return ids


def get_broadcasts(known_ids, date):
    """Return the broadcasts on air now, in the format of the channel list, that are not in known_ids."""
    payload = client.graphql(SHOWN, operation_name='Shown', cache_seconds=CACHE_SECONDS)
    items = []
    for page in (payload.get('data') or {}).values():
        items += (page or {}).get('offerItems') or []
        items += ((page or {}).get('premiumHighlights') or {}).get('resources') or []

    offers = [item.get('offerId') for item in items if LIVE_OFFER.search(item.get('componentType') or '')]
    shown = _offer_media_ids(_ask('Offers', OFFER, offers))
    highlights = [
        entry.get('contentId')
        for entry in _ask('Highlights', HIGHLIGHT, [item.get('highlightId') for item in items])
        if entry.get('contentType') in LIVE_HIGHLIGHTS
    ]
    # Out of its time an event has no media
    broadcasts = [
        entry
        for entry in _ask(
            'Broadcasts', BROADCAST.replace('{date}', date), [item for item in shown + highlights if item not in known_ids]
        )
        if entry.get('media') and entry.get('mediaId')
    ]
    # Some have only the video, and the first page shows them only while they last
    found = {*known_ids, *shown, *(entry['mediaId'] for entry in broadcasts)}
    videos = _ask('Videos', VIDEO, [item for item in highlights if item not in found])
    return broadcasts + [
        {'mediaId': video['id'], 'media': video} for video in videos if video.get('kind') == 'live' and video.get('id')
    ]
