"""Deterministic ASCII port-name normalization shared by writers and migrations."""
import re
import unicodedata

SPECIAL_TRANSLITERATION = str.maketrans({
    "ß": "ss", "ẞ": "SS", "ø": "o", "Ø": "O", "ł": "l", "Ł": "L",
    "đ": "d", "Đ": "D", "æ": "ae", "Æ": "Ae", "œ": "oe", "Œ": "Oe",
    "þ": "th", "Þ": "Th", "ð": "d", "Ð": "D", "ı": "i", "İ": "I",
})
WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
CANONICAL_PORT_OVERRIDES = {
    "pasir gudang, johor": "Pasir Gudang",
}


def ascii_text(value: str) -> str:
    translated = str(value or "").translate(SPECIAL_TRANSLITERATION)
    decomposed = unicodedata.normalize("NFKD", translated)
    return re.sub(r"\s+", " ", "".join(
        char for char in decomposed if not unicodedata.combining(char))).strip()


def _title_word(value: str) -> str:
    if len(value) > 1 and value.isupper():
        return value
    if any(char.isupper() for char in value[1:]):
        return value
    return value[:1].upper() + value[1:].lower()


def canonical_port_name(value: str) -> str:
    normalized = WORD.sub(lambda match: _title_word(match.group()), ascii_text(value))
    normalized = normalized.strip(" '’`")
    return CANONICAL_PORT_OVERRIDES.get(normalized.casefold(), normalized)


def english_port_name(value: str) -> str:
    return canonical_port_name(value).upper()
