from searchtrace.redaction import REDACTED, redact, redact_text


def test_removes_known_and_recognizable_secrets():
    text = redact_text(
        "k=plain-secret-1 exa_sk_abc123DEF Bearer abcdefgh12345 x-api-key: 1234-5678",
        ("plain-secret-1",),
    )
    for secret in ("plain-secret-1", "exa_sk_abc", "abcdefgh12345", "1234-5678"):
        assert secret not in text


def test_redacts_by_name_at_any_depth_and_keeps_the_rest():
    value = {
        "headers": [{"Authorization": "abc", "Accept": "json"}],
        "api_key": 5,
        "access_token": "t",
        "max_tokens": 100,
        "tokenizer": "bpe",
        "tags": {"a"},
    }
    assert redact(value) == {
        "headers": [{"Authorization": REDACTED, "Accept": "json"}],
        "api_key": REDACTED,
        "access_token": REDACTED,
        "max_tokens": 100,
        "tokenizer": "bpe",
        "tags": ["a"],
    }


def test_ordinary_text_is_unchanged():
    text = "What does the risk-assessment token bucket do? See sk-learn docs."
    assert redact_text(text) == text
