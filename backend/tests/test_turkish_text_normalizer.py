from app.utils.turkish_text_normalizer import (
    build_ascii_safe_slug,
    estimate_turkish_syllable_count,
    extract_structured_lyric_lines,
    fold_turkish_to_lowercase,
    fold_turkish_to_uppercase,
    normalize_turkish_lyrics_for_g2p,
    tokenize_turkish_lyrics,
)


def test_turkish_case_folding_handles_dotted_and_dotless_i() -> None:
    assert fold_turkish_to_lowercase("İSTANBUL IŞIKLAR ÇİĞDEM ÖZGÜR ÜZÜM") == (
        "istanbul ışıklar çiğdem özgür üzüm"
    )
    assert fold_turkish_to_uppercase("istanbul ışıklar çiğdem özgür üzüm") == (
        "İSTANBUL IŞIKLAR ÇİĞDEM ÖZGÜR ÜZÜM"
    )
    decomposed_dotted_capital_i = "I\u0307STANBUL"
    assert fold_turkish_to_lowercase(decomposed_dotted_capital_i) == "istanbul"


def test_tokenize_turkish_lyrics_preserves_internal_apostrophe_and_strips_punctuation() -> None:
    raw_lyrics = (
        "İstanbul’da, 'yağmur' yağarken!\r\n\r\n"
        "  Işıklar — sönüyor...   (Boğaz'ın)   kıyısında?  "
    )
    tokens = tokenize_turkish_lyrics(raw_lyrics)
    assert tokens == [
        "istanbul'da",
        "yağmur",
        "yağarken",
        "ışıklar",
        "sönüyor",
        "boğaz'ın",
        "kıyısında",
    ]


def test_tokenize_turkish_lyrics_hyphen_handling_is_configurable() -> None:
    raw_lyrics = "Söz-müzik ve --ara-- geçiş"
    assert tokenize_turkish_lyrics(raw_lyrics, preserve_internal_hyphen=False) == [
        "söz",
        "müzik",
        "ve",
        "ara",
        "geçiş",
    ]
    assert tokenize_turkish_lyrics(raw_lyrics, preserve_internal_hyphen=True) == [
        "söz-müzik",
        "ve",
        "ara",
        "geçiş",
    ]


def test_extract_structured_lyric_lines_and_g2p_normalization() -> None:
    multiline_lyrics = "\n  İlk satır, burada! \r\n   \n İkinci satır: Ilık rüzgar.\n"
    structured_lines = extract_structured_lyric_lines(multiline_lyrics)
    assert len(structured_lines) == 2
    assert structured_lines[0].normalized_words == ("ilk", "satır", "burada")
    assert structured_lines[1].normalized_words == ("ikinci", "satır", "ılık", "rüzgar")
    assert normalize_turkish_lyrics_for_g2p(multiline_lyrics) == (
        "ilk satır burada ikinci satır ılık rüzgar"
    )


def test_syllable_estimation_and_ascii_slug_generation() -> None:
    assert estimate_turkish_syllable_count("istanbul'da") == 4
    assert estimate_turkish_syllable_count("gül") == 1
    assert build_ascii_safe_slug("Boğaz'da Şarkı — 01!") == "bogaz_da_sarki_01"
