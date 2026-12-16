"""WIKI_LLM_API=openai: extraction and synthesis over /v1/chat/completions.

The OpenAI-compatible transport lets the extraction model be served by
llama-server (or Ollama's /v1) instead of Ollama's native API. These tests pin
the request mapping, the SSE reader's failure contract, and that the native
path stays the default.
"""

import json

import httpx
import pytest
import respx

from anytype_llm_wiki.wiki import config
from anytype_llm_wiki.wiki import extraction
from anytype_llm_wiki.wiki import query

BASE = "http://127.0.0.1:11500"
CHAT = f"{BASE}/v1/chat/completions"
OVERFLOW = {
    "error": {
        "code": 500,
        "message": "Context size has been exceeded.",
        "type": "server_error",
    }
}


def sse(*pieces: str, finish: str = "stop") -> bytes:
    """A chat-completions SSE body streaming ``pieces`` as content deltas."""
    lines = [
        "data: "
        + json.dumps(
            {"choices": [{"index": 0, "delta": {"content": p}, "finish_reason": None}]}
        )
        for p in pieces
    ]
    lines.append(
        "data: "
        + json.dumps({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]})
    )
    lines.append("data: [DONE]")
    return ("\n\n".join(lines) + "\n\n").encode()


def sent(route) -> list[dict]:
    return [json.loads(call.request.content) for call in route.calls]


@pytest.fixture
def openai_api(monkeypatch):
    monkeypatch.setenv("WIKI_LLM_API", "openai")
    monkeypatch.delenv("WIKI_EXTRACT_THINK", raising=False)
    monkeypatch.delenv("WIKI_LLM_SLOT", raising=False)


class TestLlmApiConfig:
    def test_default_is_native_ollama(self, monkeypatch):
        monkeypatch.delenv("WIKI_LLM_API", raising=False)
        assert config.llm_api() == "ollama"

    def test_openai_is_case_insensitive(self, monkeypatch):
        monkeypatch.setenv("WIKI_LLM_API", " OpenAI ")
        assert config.llm_api() == "openai"

    def test_unknown_value_raises(self, monkeypatch):
        monkeypatch.setenv("WIKI_LLM_API", "openia")
        with pytest.raises(ValueError, match="WIKI_LLM_API"):
            config.llm_api()


class TestLlmSlotConfig:
    def test_unset_means_no_pin(self, monkeypatch):
        monkeypatch.delenv("WIKI_LLM_SLOT", raising=False)
        assert config.llm_slot() is None

    def test_blank_means_no_pin(self, monkeypatch):
        monkeypatch.setenv("WIKI_LLM_SLOT", "  ")
        assert config.llm_slot() is None

    def test_integer_is_parsed(self, monkeypatch):
        monkeypatch.setenv("WIKI_LLM_SLOT", " 3 ")
        assert config.llm_slot() == 3

    def test_non_integer_raises(self, monkeypatch):
        monkeypatch.setenv("WIKI_LLM_SLOT", "three")
        with pytest.raises(ValueError, match="WIKI_LLM_SLOT"):
            config.llm_slot()


class TestExtractionOverOpenAI:
    @respx.mock
    def test_slot_pin_is_sent_as_id_slot(self, openai_api, monkeypatch):
        monkeypatch.setenv("WIKI_LLM_SLOT", "3")
        route = respx.post(CHAT).mock(
            return_value=httpx.Response(200, content=sse("{}"))
        )
        extraction._call_ollama_prompt_detailed(BASE, "page")
        assert sent(route)[0]["id_slot"] == 3

    @respx.mock
    def test_streamed_json_is_parsed(self, openai_api):
        route = respx.post(CHAT).mock(
            return_value=httpx.Response(
                200, content=sse('{"entities": ', '[], "concepts": []}')
            )
        )
        parsed, _resp, reason = extraction._call_ollama_prompt_detailed(BASE, "page")
        assert parsed == {"entities": [], "concepts": []}
        assert reason is None
        assert route.call_count == 1

    @respx.mock
    def test_request_maps_native_options(self, openai_api):
        route = respx.post(CHAT).mock(
            return_value=httpx.Response(200, content=sse("{}"))
        )
        extraction._call_ollama_prompt_detailed(BASE, "page")
        body = sent(route)[0]
        assert body["stream"] is True
        assert body["messages"] == [{"role": "user", "content": "page"}]
        assert body["response_format"] == {"type": "json_object"}
        assert body["reasoning_effort"] == "none"
        assert body["max_tokens"] == config.extract_output_tokens()
        assert (body["temperature"], body["seed"], body["top_p"]) == (0, 0, 1)
        for native_only in ("options", "format", "think", "num_ctx", "prompt"):
            assert native_only not in body
        assert "id_slot" not in body

    @respx.mock
    def test_thinking_on_sends_no_reasoning_override(self, openai_api, monkeypatch):
        monkeypatch.setenv("WIKI_EXTRACT_THINK", "true")
        route = respx.post(CHAT).mock(
            return_value=httpx.Response(200, content=sse("{}"))
        )
        extraction._call_ollama_prompt_detailed(BASE, "page")
        assert "reasoning_effort" not in sent(route)[0]

    @respx.mock
    def test_pool_overflow_is_absorbed_by_the_second_attempt(self, openai_api):
        route = respx.post(CHAT).mock(
            side_effect=[
                httpx.Response(500, json=OVERFLOW),
                httpx.Response(200, content=sse('{"entities": []}')),
            ]
        )
        parsed, _resp, reason = extraction._call_ollama_prompt_detailed(BASE, "page")
        assert parsed == {"entities": []}
        assert reason is None
        assert route.call_count == 2

    @respx.mock
    def test_two_failures_report_the_last_reason(self, openai_api):
        respx.post(CHAT).mock(return_value=httpx.Response(500, json=OVERFLOW))
        parsed, _resp, reason = extraction._call_ollama_prompt_detailed(BASE, "page")
        assert parsed is None
        assert reason == "http_error: 500"

    @respx.mock
    def test_length_finish_is_output_truncated(self, openai_api):
        respx.post(CHAT).mock(
            return_value=httpx.Response(
                200, content=sse('{"entities": [', finish="length")
            )
        )
        parsed, _resp, reason = extraction._call_ollama_prompt_detailed(BASE, "page")
        assert parsed is None
        assert reason == "output_truncated"

    @respx.mock
    def test_sse_error_event_is_a_stream_error(self, openai_api):
        body = b'error: {"code": 500, "message": "Context size has been exceeded."}\n\n'
        respx.post(CHAT).mock(return_value=httpx.Response(200, content=body))
        parsed, _resp, reason = extraction._call_ollama_prompt_detailed(BASE, "page")
        assert parsed is None
        assert reason == "stream_error: Context size has been exceeded."

    @respx.mock
    def test_stream_without_finish_reason_is_a_failure(self, openai_api):
        partial = b'data: {"choices": [{"index": 0, "delta": {"content": "{}"}, "finish_reason": null}]}\n\n'
        respx.post(CHAT).mock(return_value=httpx.Response(200, content=partial))
        parsed, _resp, reason = extraction._call_ollama_prompt_detailed(BASE, "page")
        assert parsed is None
        assert reason == "stream_error: stream ended before done"

    @respx.mock
    def test_model_not_found_short_circuits(self, openai_api):
        route = respx.post(CHAT).mock(
            return_value=httpx.Response(
                404,
                json={
                    "error": {"message": 'model "x" not found, try pulling it first'}
                },
            )
        )
        parsed, resp, reason = extraction._call_ollama_prompt_detailed(BASE, "page")
        assert parsed is None and reason is None
        assert resp.status_code == 404
        assert route.call_count == 1


class TestNativeStaysDefault:
    @respx.mock
    def test_unset_api_uses_api_generate(self, monkeypatch):
        monkeypatch.delenv("WIKI_LLM_API", raising=False)
        generate = respx.post(f"{BASE}/api/generate").mock(
            return_value=httpx.Response(
                200, json={"response": '{"entities": []}', "done": True}
            )
        )
        parsed, _resp, _reason = extraction._call_ollama_prompt_detailed(BASE, "page")
        assert parsed == {"entities": []}
        assert generate.call_count == 1
        assert sent(generate)[0]["format"] == "json"


class TestSynthesisOverOpenAI:
    @respx.mock
    def test_prose_answer_is_returned(self, openai_api):
        route = respx.post(CHAT).mock(
            return_value=httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": " The answer. ",
                            },
                        }
                    ]
                },
            )
        )
        assert query._call_ollama_synthesis(BASE, "question") == "The answer."
        body = sent(route)[0]
        assert body["stream"] is False
        assert "response_format" not in body
        assert body["reasoning_effort"] == "none"
        assert "options" not in body
        assert "id_slot" not in body

    @respx.mock
    def test_slot_pin_is_sent_as_id_slot(self, openai_api, monkeypatch):
        monkeypatch.setenv("WIKI_LLM_SLOT", "3")
        route = respx.post(CHAT).mock(
            return_value=httpx.Response(
                200,
                json={
                    "choices": [
                        {"index": 0, "message": {"role": "assistant", "content": "A."}}
                    ]
                },
            )
        )
        query._call_ollama_synthesis(BASE, "question")
        assert sent(route)[0]["id_slot"] == 3

    @respx.mock
    def test_empty_first_answer_is_retried(self, openai_api):
        route = respx.post(CHAT).mock(
            side_effect=[
                httpx.Response(500, json=OVERFLOW),
                httpx.Response(
                    200, json={"choices": [{"message": {"content": "Second."}}]}
                ),
            ]
        )
        assert query._call_ollama_synthesis(BASE, "question") == "Second."
        assert route.call_count == 2

    @respx.mock
    def test_model_not_found_is_a_config_error(self, openai_api):
        respx.post(CHAT).mock(
            return_value=httpx.Response(
                404, json={"error": {"message": "model not found"}}
            )
        )
        assert "ollama_model_not_pulled" in query._call_ollama_synthesis(
            BASE, "question"
        )
