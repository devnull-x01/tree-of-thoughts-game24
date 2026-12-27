from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from groq import GroqError

from src.llm_client import LLMRequestError, generate_text


class MockGroqError(GroqError):
    pass


def test_generate_text_normalizes_provider_error() -> None:
    client = MagicMock()
    error = MockGroqError("mock 429")
    error.response = SimpleNamespace(status_code=429)
    client.chat.completions.create.side_effect = error

    with pytest.raises(LLMRequestError, match="HTTP 429"):
        generate_text(client, "test-model", "test prompt")


def test_generate_text_normalizes_empty_choices() -> None:
    client = MagicMock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[],
        usage=None,
    )

    with pytest.raises(LLMRequestError, match="no choices"):
        generate_text(client, "test-model", "test prompt")


def test_generate_text_normalizes_connection_error() -> None:
    client = MagicMock()
    client.chat.completions.create.side_effect = TimeoutError("timed out")

    with pytest.raises(LLMRequestError, match="connection/request"):
        generate_text(client, "test-model", "test prompt")
