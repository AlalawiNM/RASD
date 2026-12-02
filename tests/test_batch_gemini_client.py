"""Regression: keep Gemini client open throughout the synchronous request."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google import genai
from ai.report_generation.batch_report import _request_narrative


@pytest.mark.parametrize("failure", [False, True])
def test_client_lifetime(monkeypatch, failure):
    client = MagicMock()
    active = False

    def enter():
        nonlocal active
        active = True
        return client

    def exit_client(*args):
        nonlocal active
        active = False

    def generate(**kwargs):
        assert active, "Client must remain open while generating"
        if failure:
            raise RuntimeError("Mock request failure")
        return SimpleNamespace(text='{"findings": [], "alerts": []}')

    client.__enter__.side_effect = enter
    client.__exit__.side_effect = exit_client
    client.models.generate_content.side_effect = generate
    factory = MagicMock(return_value=client)
    monkeypatch.setattr(genai, "Client", factory)
    if failure:
        with pytest.raises(RuntimeError, match="Mock request failure"):
            _request_narrative([], [], "test-model", "dummy-key")
    else:
        result = _request_narrative([], [], "test-model", "dummy-key")
        assert result.findings == [] and result.alerts == []
    factory.assert_called_once_with(api_key="dummy-key")
    client.models.generate_content.assert_called_once()
    client.__exit__.assert_called_once()
    assert not active
