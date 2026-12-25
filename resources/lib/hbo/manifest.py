"""Adapt an HBO Max manifest to what the device can play.

Without the hardware protection (Widevine L1) the service only gives the keys of the lower qualities, and one
refused key stops the whole video. The qualities out of reach leave the manifest, and so do their keys.
"""

import base64
import struct
import uuid
from urllib.parse import urljoin
from xml.dom.minidom import parseString

WIDEVINE_ID = 'edef8ba9-79d6-4ace-a3c8-27dcd51d21ed'
WIDEVINE_URI = f'urn:uuid:{WIDEVINE_ID}'
# Above this height the service refuses the keys to devices without hardware protection
BASIC_MAX_HEIGHT = 580


def _varint(data, position):
    value = shift = 0
    while True:
        byte = data[position]
        position += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return value, position


def _fields(data):
    """Yield (field number, value of a byte field or None, raw bytes) of a protobuf message."""
    position = 0
    while position < len(data):
        start = position
        tag, position = _varint(data, position)
        value = None
        if tag & 7 == 0:
            _, position = _varint(data, position)
        elif tag & 7 == 2:
            size, position = _varint(data, position)
            value = data[position:position + size]
            position += size
        elif tag & 7 in (1, 5):
            position += 8 if tag & 7 == 1 else 4
        else:
            raise ValueError('unknown protobuf field')
        if position > len(data):
            raise ValueError('incomplete protobuf field')
        yield tag >> 3, value, data[start:position]


def keep_keys(pssh, kids):
    """Return a Widevine pssh box (base64) that only asks for these keys, given as 32 hex digits."""
    box = base64.b64decode(pssh)
    if box[4:8] != b'pssh' or box[12:28] != uuid.UUID(WIDEVINE_ID).bytes:
        return pssh
    position = 28
    if box[8]:
        position += 4 + 16 * struct.unpack('>I', box[28:32])[0]
    size = struct.unpack('>I', box[position:position + 4])[0]
    data = box[position + 4:position + 4 + size]
    fields = list(_fields(data))
    kept = [raw for number, value, raw in fields if number != 2 or value.hex() in kids]
    if len(kept) == len(fields) or not any(number == 2 and value.hex() in kids for number, value, _ in fields):
        return pssh
    data = b''.join(kept)
    body = b'pssh' + b'\0\0\0\0' + uuid.UUID(WIDEVINE_ID).bytes + struct.pack('>I', len(data)) + data
    return base64.b64encode(struct.pack('>I', len(body) + 4) + body).decode('ascii')


def _protections(node):
    return [
        entry
        for entry in node.getElementsByTagName('ContentProtection')
        if entry.getAttribute('schemeIdUri').lower() == WIDEVINE_URI
    ]


def _height(video):
    heights = [video.getAttribute('maxHeight'), video.getAttribute('height')]
    heights += [entry.getAttribute('height') for entry in video.getElementsByTagName('Representation')]
    return max([int(height) for height in heights if height.isdigit()] or [0])


def _is_video(adaptation):
    kind = adaptation.getAttribute('contentType') or adaptation.getAttribute('mimeType')
    if not kind:
        kind = next((r.getAttribute('mimeType') for r in adaptation.getElementsByTagName('Representation')), '')
    return kind.startswith('video')


def adapt(text, address, secure):
    """Return the manifest ready for the player; address is where it came from."""
    document = parseString(text.encode('utf-8'))
    root = document.documentElement

    # The player does not mix protected and open periods; the open ones are only the opening vignette
    periods = root.getElementsByTagName('Period')
    if any(_protections(period) for period in periods):
        start = periods[0].getAttribute('start')
        kept = [period for period in periods if _protections(period)]
        for period in periods:
            if period not in kept:
                period.parentNode.removeChild(period)
        if kept[0] is not periods[0] and start:
            kept[0].setAttribute('start', start)

    for period in root.getElementsByTagName('Period'):
        videos = [entry for entry in period.getElementsByTagName('AdaptationSet') if _is_video(entry)]
        high = [entry for entry in videos if _protections(entry) and _height(entry) >= BASIC_MAX_HEIGHT]
        if secure:
            for entry in high:
                for protection in _protections(entry):
                    protection.setAttribute('xmlns:widevine', 'urn:mpeg:widevine:2013')
                    level = document.createElement('widevine:license')
                    level.setAttribute('robustness_level', 'HW_SECURE_CODECS_REQUIRED')
                    protection.appendChild(level)
        elif len(high) < len(videos):
            for entry in high:
                entry.parentNode.removeChild(entry)

    kids = {
        entry.getAttribute('cenc:default_KID').replace('-', '').lower()
        for entry in root.getElementsByTagName('ContentProtection')
    } - {''}
    if kids:
        for protection in _protections(root):
            for box in protection.getElementsByTagName('cenc:pssh'):
                if box.firstChild:
                    box.firstChild.nodeValue = keep_keys(box.firstChild.nodeValue.strip(), kids)

    # The player reads this from another address, so the relative ones need their origin
    bases = [entry for entry in root.childNodes if entry.nodeName == 'BaseURL']
    if bases:
        for base in bases:
            if base.firstChild:
                base.firstChild.nodeValue = urljoin(address, base.firstChild.nodeValue.strip())
    else:
        base = document.createElement('BaseURL')
        base.appendChild(document.createTextNode(urljoin(address, '.')))
        root.insertBefore(base, root.firstChild)
    return root.toxml()
