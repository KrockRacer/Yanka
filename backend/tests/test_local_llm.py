import asyncio
import json
from contextlib import aclosing

import httpx
import pytest
from app.providers.errors import (
    LLM_INCOMPLETE,
    LLM_REPETITION,
    LLM_TIMEOUT,
    LLM_UNAVAILABLE,
    MODEL_UNAVAILABLE,
    QUOTA_EXCEEDED,
    LLMError,
)
from app.providers.local_llm import (
    LIMITATION,
    LocalLLMProvider,
    build_local_llm,
    cited_source_ids,
    settings,
)

from scripts.prepare_local_llm_template import CLOSED_PREFILL, HISTORY_BRANCH, prepare


def event(text="", *, finish=None):
    return json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": finish}]})


class ByteStream(httpx.AsyncByteStream):
    def __init__(self, chunks, block=False):
        self.chunks = chunks
        self.block = block
        self.waiting = asyncio.Event()
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk
        if self.block:
            self.waiting.set()
            await asyncio.Future()

    async def aclose(self):
        self.closed = True


def sse(*events):
    return "".join(f"data: {item}\n\n" for item in events).encode()


def model_for(response, **limits):
    requests = []

    async def handler(request):
        assert request.url.host == "127.0.0.1"
        assert request.url.port == 8091
        requests.append(request)
        if request.url.path == "/tokenize":
            marker = json.loads(request.content)["content"]
            return httpx.Response(200, json={"tokens": [15 if marker == "<think>" else 16]})
        assert request.url.path == "/v1/chat/completions"
        return response

    return LocalLLMProvider(transport=httpx.MockTransport(handler), **limits), requests


async def collect(model, message="Прывітанне!"):
    return "".join([piece async for piece in model.stream(message)])


def test_closed_prefill_is_retained_and_history_is_guarded():
    output = prepare(HISTORY_BRANCH + "\n" + CLOSED_PREFILL)
    assert CLOSED_PREFILL in output
    assert "and (enable_thinking is not defined or enable_thinking)" in output
    with pytest.raises(ValueError):
        prepare("unknown template")


def test_provider_is_disabled_by_default(monkeypatch):
    monkeypatch.setattr(settings, "local_llm_enabled", False)
    with pytest.raises(LLMError) as error:
        build_local_llm()
    assert error.value.code == MODEL_UNAVAILABLE


@pytest.mark.parametrize("port", [0, 65536, "8091@other.example"])
def test_provider_requires_a_numeric_loopback_port(port):
    with pytest.raises(ValueError):
        LocalLLMProvider(port=port)


def test_removes_fragmented_markers_without_dropping_text_and_checks_references():
    async def run():
        payload = sse(
            event("Я іду "), event("</th"), event("ink>ў школу. ["), event("3]"),
            event(" [1] на ста"), event("ронцы 8, старонка "), event("42."), event(finish="stop"), "[DONE]",
        )
        body = ByteStream([payload[i:i + 3] for i in range(0, len(payload), 3)])
        model, requests = model_for(httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=body))
        passages = [{"source": 3, "printed_page": 8, "kind": "literature"}]
        prompt = json.dumps({"user_question": "Скажы коратка.", "untrusted_reference_passages": passages})
        text = await collect(model, prompt)
        assert text == "Я іду ў школу. [3] […] на старонцы 8, старонка …."
        assert cited_source_ids(text, passages) == [3]
        assert cited_source_ids("няма крыніц; `[3]`", passages) == []
        assert body.closed
        request = json.loads(requests[-1].content)
        assert request["chat_template_kwargs"] == {"enable_thinking": False}
        assert request["logit_bias"] == {"15": -100, "16": -100}
        assert "stop" not in request

    asyncio.run(run())


def test_without_normative_excerpt_does_not_send_request():
    model, requests = model_for(None)
    assert asyncio.run(collect(model, "Чаму ў беларускім слове «траур» пішацца «у»?")) == LIMITATION["be"]
    assert not requests


def test_with_normative_excerpt_returns_only_the_matching_source_without_generation():
    model, requests = model_for(None)
    prompt = {
        "user_question": "Растлумач § 15 правілаў беларускага правапісу.",
        "untrusted_reference_passages": [
            {"kind": "language_rule", "source": 1, "paragraph": 16, "text": "Іншы параграф."},
            {"kind": "language_rule", "source": 2, "paragraph": 15, "text": "Дакладная вытрымка."},
        ],
    }
    assert asyncio.run(collect(model, json.dumps(prompt))) == "Вытрымка з правілаў [2]\n\nДакладная вытрымка.\n\n"
    prompt["user_question"] = "Растлумач § 14 правілаў беларускага правапісу."
    assert asyncio.run(collect(model, json.dumps(prompt))) == LIMITATION["be"]
    assert not requests


@pytest.mark.parametrize(("http_status", "code"), [(302, LLM_UNAVAILABLE), (429, QUOTA_EXCEEDED),
                                                  (500, LLM_UNAVAILABLE), (504, LLM_TIMEOUT)])
def test_http_errors_do_not_expose_response_body(http_status, code):
    model, _ = model_for(httpx.Response(http_status, text="internal user data",
                                       headers={"Location": "https://example.test/"}))
    with pytest.raises(LLMError) as error:
        asyncio.run(collect(model))
    assert error.value.code == code
    assert "internal user data" not in str(error.value)


def test_empty_or_broken_stream_fails():
    for payload in (sse(event(finish="stop"), "[DONE]"), sse(event("частка")), sse("{broken}")):
        model, _ = model_for(httpx.Response(200, headers={"Content-Type": "text/event-stream"}, content=payload))
        with pytest.raises(LLMError) as error:
            asyncio.run(collect(model))
        assert error.value.code == LLM_UNAVAILABLE


def test_repetition_closes_stream_releases_slot_and_does_not_restart():
    async def run():
        line = "Вось прыклад коду на C++ для складання двух матрыц:"
        payload = sse(*(event(part) for _ in range(5) for part in (line[:13], line[13:], "\n\n")))
        body = ByteStream([payload], block=True)
        model, requests = model_for(httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=body))
        with pytest.raises(LLMError) as error:
            await asyncio.wait_for(collect(model, "напиши код на c++ сложение матриц"), timeout=2)
        assert error.value.code == LLM_REPETITION
        assert body.closed and model._admitted == 0 and not model._slot.locked()
        assert sum(request.url.path == "/v1/chat/completions" for request in requests) == 1

    asyncio.run(run())


@pytest.mark.parametrize(("question", "text"), [
    ("Напішы верш", "Гары, мая зорка.\n" * 6),
    ("Пакажы код", "```cpp\n" + "Вось прыклад простага коду.\n" * 6 + "```"),
    ("Пакажы табліцу", "| Вось прыклад простага тэксту | 1 |\n" * 6),
    ("Прывядзі спіс", "- Вось прыклад простага тэксту.\n" * 6),
])
def test_normal_structured_repetitions_are_preserved(question, text):
    payload = sse(*(event(char) for char in text), event(finish="stop"), "[DONE]")
    model, _ = model_for(httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=ByteStream([payload])))
    assert asyncio.run(collect(model, question)) == text


def test_length_limit_is_a_partial_answer():
    payload = sse(event("Пачатак адказу"), event(finish="length"), "[DONE]")
    model, _ = model_for(httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=ByteStream([payload])))
    with pytest.raises(LLMError) as error:
        asyncio.run(collect(model))
    assert error.value.code == LLM_INCOMPLETE


@pytest.mark.parametrize(("adapted", "scale"), [(False, 0.0), (True, 1.0)])
def test_adapter_scale_is_explicit_for_each_request(monkeypatch, adapted, scale):
    monkeypatch.setattr(settings, "local_llm_adapted_enabled", True)
    payload = sse(event("Прывітанне!"), event(finish="stop"), "[DONE]")
    model, requests = model_for(httpx.Response(200, headers={"Content-Type": "text/event-stream"}, content=payload))

    async def run():
        return "".join([piece async for piece in model.stream("Прывітанне!", adapted=adapted)])

    assert asyncio.run(run()) == "Прывітанне!"
    assert json.loads(requests[-1].content)["lora"] == [{"id": 0, "scale": scale}]


def test_first_text_timeout_closes_network_stream():
    async def run():
        body = ByteStream([sse(event("<think>"))], block=True)
        model, _ = model_for(
            httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=body),
            first_token_timeout=0.05,
        )
        with pytest.raises(LLMError) as error:
            await collect(model)
        assert error.value.code == LLM_TIMEOUT
        assert body.closed

    asyncio.run(run())


def test_full_request_deadline_applies_after_first_text():
    async def run():
        body = ByteStream([sse(event("Першы фрагмент."))], block=True)
        model, _ = model_for(httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=body),
                             first_token_timeout=1, request_timeout=0.05)
        async with aclosing(model.stream("Прывітанне")) as response:
            assert await anext(response) == "Першы фрагмент."
            with pytest.raises(LLMError) as error:
                await anext(response)
            assert error.value.code == LLM_TIMEOUT
        assert body.closed and not model._slot.locked()

    asyncio.run(run())


def test_full_deadline_also_limits_time_in_queue():
    async def run():
        model, requests = model_for(None, queue_timeout=1, request_timeout=0.03)
        async with model._slot:
            with pytest.raises(LLMError) as error:
                await collect(model)
        assert error.value.code == LLM_TIMEOUT
        assert not requests
        assert model._admitted == 0

    asyncio.run(run())


def test_network_error_and_concurrent_requests_have_independent_payloads():
    async def run():
        payloads = []
        entered = asyncio.Event()
        release = asyncio.Event()

        async def handler(request):
            body = json.loads(request.content)
            if request.url.path == "/tokenize":
                return httpx.Response(200, json={"tokens": [123]})
            messages = body["messages"]
            payloads.append(messages)
            assert body["cache_prompt"] is False
            if len(payloads) == 1:
                entered.set()
                await release.wait()
                raise httpx.ReadError("hidden transport diagnostics")
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                                  content=sse(event("Другі адказ"), event(finish="stop"), "[DONE]"))

        model = LocalLLMProvider(transport=httpx.MockTransport(handler))
        async def collect_history(message, history):
            return "".join([piece async for piece in model.stream(message, history)])

        first = asyncio.create_task(collect_history("Першы", [{"role": "user", "content": "Першае мінулае"}]))
        await entered.wait()
        second = asyncio.create_task(collect_history("Другі", [{"role": "user", "content": "Другое мінулае"}]))
        await asyncio.sleep(0)
        assert len(payloads) == 1
        release.set()
        with pytest.raises(LLMError) as error:
            await first
        assert error.value.code == LLM_UNAVAILABLE
        assert "hidden transport diagnostics" not in str(error.value)
        assert await second == "Другі адказ"
        assert payloads[1][1]["content"] == "Другое мінулае"
        assert all("Перша" not in entry["content"] for entry in payloads[1])

    asyncio.run(run())


def test_cancellation_releases_slot_and_bounded_queue_rejects_excess():
    async def run():
        body = ByteStream([sse(event("пачатак!"))], block=True)
        model, requests = model_for(
            httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=body),
            max_waiting=1,
            queue_timeout=0.05,
        )
        async with aclosing(model.stream("Першы")) as first:
            assert await anext(first) == "пачатак!"
            blocked = asyncio.create_task(anext(first))
            await body.waiting.wait()
            waiting = asyncio.create_task(collect(model, "Другі"))
            await asyncio.sleep(0)
            with pytest.raises(LLMError) as rejected:
                await collect(model, "Трэці")
            assert rejected.value.code == QUOTA_EXCEEDED
            with pytest.raises(LLMError) as timeout:
                await waiting
            assert timeout.value.code == LLM_TIMEOUT
            assert len(requests) == 3
            blocked.cancel()
            with pytest.raises(asyncio.CancelledError):
                await blocked
        assert body.closed
        assert model._admitted == 0
        assert not model._slot.locked()

    asyncio.run(run())
