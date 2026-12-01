"""Phase 03: message content filters.

Seam under test: classify(text) returning "send", "ignore",
"prohibited", or "filler". Fixtures mirror the examples in the current
code comments and the exact legacy regex shapes.
"""

import message_filters


def test_normal_message_sends():
    assert message_filters.classify("hello William, how are you?") == "send"


def test_ignore_prefix_blocked():
    assert message_filters.classify("!ignore do not reply") == "ignore"


def test_ignore_prefix_with_leading_space():
    assert message_filters.classify("   !ignore this") == "ignore"


def test_ignore_word_mid_message_sends():
    assert message_filters.classify("please do not !ignore me") == "send"


def test_prohibited_pair_blocked():
    assert message_filters.classify("my girlfriend knows prodeh") == "prohibited"


def test_prohibited_pair_obfuscated():
    assert message_filters.classify("my g.f. knows p r o d e h") == "prohibited"


def test_single_prohibited_word_sends():
    assert message_filters.classify("my girlfriend is nice") == "send"
    assert message_filters.classify("prodeh is here") == "send"


def test_filler_words_blocked():
    for filler in ["umm", "uh", "hmm", "hm", "huh", "ok", "okay", "lol",
                   "lmao", "brb", "idk", "?", "???", "...", "  umm  "]:
        assert message_filters.classify(filler) == "filler", filler


def test_filler_case_insensitive():
    assert message_filters.classify("UMM") == "filler"
    assert message_filters.classify("LOL") == "filler"


def test_longer_message_with_filler_word_sends():
    assert message_filters.classify("ok let's go fishing") == "send"


def test_mention_only_ignored():
    assert message_filters.classify("<@123456789012345678>") == "ignore"
    assert message_filters.classify("<@!123456789012345678>") == "ignore"
    assert message_filters.classify("  <@123456789012345678>  ") == "ignore"


def test_mention_with_text_sends():
    assert message_filters.classify("<@123456789012345678> hello") == "send"
    assert message_filters.classify("hey <@123456789012345678>") == "send"
