
import unicodedata


def sort_key(name):
    """Alphabetical order that ignores accents and case."""
    normalized = unicodedata.normalize('NFKD', name.lstrip('+').strip())
    return ''.join(ch for ch in normalized if not unicodedata.combining(ch)).casefold()
