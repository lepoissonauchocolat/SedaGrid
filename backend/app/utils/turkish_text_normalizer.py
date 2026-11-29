import re
import unicodedata
from dataclasses import dataclass

TURKISH_LOWERCASE_CHARACTER_SET = frozenset("abcçdefgğhıijklmnoöprsştuüvyzâîû")
TURKISH_VOWEL_CHARACTER_SET = frozenset("aeıioöuüâîû")

APOSTROPHE_EQUIVALENTS_TRANSLATION = str.maketrans(
    {
        "\u2019": "'",
        "\u2018": "'",
        "\u02bc": "'",
        "\u2032": "'",
        "`": "'",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
        "\u00a0": " ",
    }
)

WHITESPACE_RUN_PATTERN = re.compile(r"[ \t\f\v]+")


@dataclass(frozen=True)
class NormalizedLyricLine:
    line_index: int
    original_line_text: str
    normalized_words: tuple[str, ...]


def normalize_unicode_nfc(raw_text: str) -> str:
    return unicodedata.normalize("NFC", raw_text)


def fold_turkish_to_lowercase(raw_text: str) -> str:
    normalized_text = normalize_unicode_nfc(raw_text)
    folded_characters: list[str] = []
    for character in normalized_text:
        if character == "\u0130":
            folded_characters.append("i")
        elif character == "I":
            folded_characters.append("\u0131")
        else:
            folded_characters.append(character.lower())
    return "".join(folded_characters)


def fold_turkish_to_uppercase(raw_text: str) -> str:
    normalized_text = normalize_unicode_nfc(raw_text)
    folded_characters: list[str] = []
    for character in normalized_text:
        if character == "i":
            folded_characters.append("\u0130")
        elif character == "\u0131":
            folded_characters.append("I")
        else:
            folded_characters.append(character.upper())
    return "".join(folded_characters)


def normalize_lyric_lines(raw_lyrics: str) -> list[str]:
    normalized_text = normalize_unicode_nfc(raw_lyrics).translate(
        APOSTROPHE_EQUIVALENTS_TRANSLATION
    )
    unified_newlines = normalized_text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned_lines: list[str] = []
    for raw_line in unified_newlines.split("\n"):
        collapsed_line = WHITESPACE_RUN_PATTERN.sub(" ", raw_line).strip()
        if collapsed_line:
            cleaned_lines.append(collapsed_line)
    return cleaned_lines


def is_turkish_word_character(character: str) -> bool:
    return character in TURKISH_LOWERCASE_CHARACTER_SET or character.isalpha()


def extract_tokens_from_fragment(
    folded_fragment: str,
    preserve_internal_apostrophe: bool,
    preserve_internal_hyphen: bool,
) -> list[str]:
    allowed_internal_marks: set[str] = set()
    if preserve_internal_apostrophe:
        allowed_internal_marks.add("'")
    if preserve_internal_hyphen:
        allowed_internal_marks.add("-")

    extracted_tokens: list[str] = []
    current_characters: list[str] = []
    fragment_length = len(folded_fragment)

    for character_index, character in enumerate(folded_fragment):
        if is_turkish_word_character(character):
            current_characters.append(character)
            continue

        if character in allowed_internal_marks:
            has_preceding_letter = bool(current_characters) and is_turkish_word_character(
                current_characters[-1]
            )
            has_following_letter = (
                character_index + 1 < fragment_length
                and is_turkish_word_character(folded_fragment[character_index + 1])
            )
            if has_preceding_letter and has_following_letter:
                current_characters.append(character)
                continue

        if current_characters:
            extracted_tokens.append("".join(current_characters))
            current_characters = []

    if current_characters:
        extracted_tokens.append("".join(current_characters))

    return extracted_tokens


def tokenize_turkish_lyrics(
    raw_lyrics: str,
    preserve_internal_apostrophe: bool = True,
    preserve_internal_hyphen: bool = False,
) -> list[str]:
    tokens: list[str] = []
    for cleaned_line in normalize_lyric_lines(raw_lyrics):
        folded_line = fold_turkish_to_lowercase(cleaned_line)
        for whitespace_fragment in folded_line.split(" "):
            if not whitespace_fragment:
                continue
            tokens.extend(
                extract_tokens_from_fragment(
                    folded_fragment=whitespace_fragment,
                    preserve_internal_apostrophe=preserve_internal_apostrophe,
                    preserve_internal_hyphen=preserve_internal_hyphen,
                )
            )
    return tokens


def extract_structured_lyric_lines(
    raw_lyrics: str,
    preserve_internal_apostrophe: bool = True,
    preserve_internal_hyphen: bool = False,
) -> list[NormalizedLyricLine]:
    structured_lines: list[NormalizedLyricLine] = []
    for line_index, cleaned_line in enumerate(normalize_lyric_lines(raw_lyrics)):
        folded_line = fold_turkish_to_lowercase(cleaned_line)
        line_tokens: list[str] = []
        for whitespace_fragment in folded_line.split(" "):
            if not whitespace_fragment:
                continue
            line_tokens.extend(
                extract_tokens_from_fragment(
                    folded_fragment=whitespace_fragment,
                    preserve_internal_apostrophe=preserve_internal_apostrophe,
                    preserve_internal_hyphen=preserve_internal_hyphen,
                )
            )
        if line_tokens:
            structured_lines.append(
                NormalizedLyricLine(
                    line_index=line_index,
                    original_line_text=cleaned_line,
                    normalized_words=tuple(line_tokens),
                )
            )
    return structured_lines


def normalize_turkish_lyrics_for_g2p(
    raw_lyrics: str,
    preserve_internal_apostrophe: bool = True,
    preserve_internal_hyphen: bool = False,
) -> str:
    return " ".join(
        tokenize_turkish_lyrics(
            raw_lyrics=raw_lyrics,
            preserve_internal_apostrophe=preserve_internal_apostrophe,
            preserve_internal_hyphen=preserve_internal_hyphen,
        )
    )


def estimate_turkish_syllable_count(normalized_word: str) -> int:
    vowel_count = sum(
        1 for character in normalized_word if character in TURKISH_VOWEL_CHARACTER_SET
    )
    return max(1, vowel_count)


def build_ascii_safe_slug(raw_identifier: str, fallback_slug: str = "recording") -> str:
    folded_text = fold_turkish_to_lowercase(raw_identifier)
    turkish_ascii_translation = str.maketrans(
        {
            "ç": "c",
            "ğ": "g",
            "ı": "i",
            "ö": "o",
            "ş": "s",
            "ü": "u",
            "â": "a",
            "î": "i",
            "û": "u",
        }
    )
    transliterated = folded_text.translate(turkish_ascii_translation)
    cleaned_characters: list[str] = []
    previous_was_underscore = False
    for character in transliterated:
        if ("a" <= character <= "z") or ("0" <= character <= "9"):
            cleaned_characters.append(character)
            previous_was_underscore = False
        elif not previous_was_underscore:
            cleaned_characters.append("_")
            previous_was_underscore = True
    slug = "".join(cleaned_characters).strip("_")
    return slug[:64] if slug else fallback_slug
