from typing import Any

from seu_hpc.output import redact, redact_text


def test_redacts_nested_credentials() -> None:
    value = {"Authorization": "Bearer secret", "nested": [{"refresh_token": "secret"}]}
    result: dict[str, Any] = redact(value)
    assert result["Authorization"] == "[REDACTED]"
    assert result["nested"][0]["refresh_token"] == "[REDACTED]"


def test_redacts_inline_bearer_and_query_token() -> None:
    text = redact_text("Bearer abc123 access_token=def456")
    assert "abc123" not in text
    assert "def456" not in text
