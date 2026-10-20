"""Phase 02: shared text utilities.

Seams under test: normalize_dashes, split_sentences, clean_response,
extract_think_content. Expected values are literals taken from the
current behavior of main.send_chunked_message and
responses.clean_response / extract_response_content.
"""

import text_utils


def test_em_dash_becomes_comma():
    assert text_utils.normalize_dashes("well\u2014actually") == "well, actually"


def test_em_dash_without_spaces():
    assert text_utils.normalize_dashes("a\u2014b") == "a, b"


def test_en_dash_becomes_hyphen():
    assert text_utils.normalize_dashes("pages 3\u20135") == "pages 3-5"


def test_non_breaking_hyphen_becomes_hyphen():
    assert text_utils.normalize_dashes("well\u2011known") == "well-known"


def test_plain_text_untouched():
    assert text_utils.normalize_dashes("just a normal sentence.") == (
        "just a normal sentence."
    )


def test_split_on_mixed_delimiters():
    assert text_utils.split_sentences("Hello. How are you? Fine\nThanks") == [
        "Hello.",
        "How are you?",
        "Fine",
        "Thanks",
    ]


def test_split_trailing_fragment_kept():
    assert text_utils.split_sentences("Hi. Bye") == ["Hi.", "Bye"]


def test_split_empty_gives_empty():
    assert text_utils.split_sentences("   ") == []


def test_clean_strips_think_tags_and_dashes():
    assert (
        text_utils.clean_response("  <think>hmm</think>well\u2014hi  ")
        == "hmmwell, hi"
    )


def test_extract_drops_think_block():
    assert (
        text_utils.extract_think_content("before<think>hidden</think>after")
        == "beforeafter"
    )


def test_extract_without_tags_returns_full():
    assert text_utils.extract_think_content("plain") == "plain"


def test_main_and_responses_agree_on_dashes():
    import responses

    fixture = "a\u2014b and c\u2013d plus e\u2011f"
    assert responses.clean_response(fixture) == text_utils.clean_response(fixture)
