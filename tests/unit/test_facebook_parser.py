from app.domain.models.message import MessageChannel
from app.infrastructure.clients.parsers.facebook import FacebookPayloadParser


def _event(mid: str, message: dict | None = None, **extra) -> dict:
    event = {"sender": {"id": "USER"}, "recipient": {"id": "PAGE"}, "timestamp": 1, **extra}
    if message is not None:
        event["message"] = {"mid": mid, **message}
    return event


def _payload(*entries: list[dict]) -> dict:
    return {"object": "page", "entry": [{"id": "PAGE", "time": 1, "messaging": list(e)} for e in entries]}


def test_parse_all_returns_every_event_of_every_entry_in_order() -> None:
    data = _payload(
        [_event("a", {"text": "uno"}), _event("b", {"text": "dos"})],
        [_event("c", {"text": "tres"})],
    )

    messages = FacebookPayloadParser().parse_all(data)

    assert [m.external_message_id for m in messages] == ["a", "b", "c"]
    assert [m.text for m in messages] == ["uno", "dos", "tres"]
    assert all(m.channel == MessageChannel.MESSENGER for m in messages)


def test_an_image_without_text_is_kept_with_its_urls() -> None:
    data = _payload(
        [
            _event(
                "img",
                {
                    "attachments": [
                        {"type": "image", "payload": {"url": "https://cdn/1.jpg"}},
                        {"type": "image", "payload": {"url": "https://cdn/2.jpg"}},
                    ]
                },
            )
        ]
    )

    [message] = FacebookPayloadParser().parse_all(data)

    assert message.text == ""
    assert message.image_urls == ["https://cdn/1.jpg", "https://cdn/2.jpg"]


def test_text_with_image_keeps_both() -> None:
    data = _payload(
        [_event("x", {"text": "¿tiene?", "attachments": [{"type": "image", "payload": {"url": "https://cdn/1.jpg"}}]})]
    )

    [message] = FacebookPayloadParser().parse_all(data)

    assert message.text == "¿tiene?"
    assert message.image_urls == ["https://cdn/1.jpg"]


def test_events_without_a_usable_message_are_skipped() -> None:
    data = _payload(
        [
            {"sender": {"id": "USER"}, "recipient": {"id": "PAGE"}, "delivery": {"mids": ["a"]}},
            _event("echo", {"text": "respuesta de la página", "is_echo": True}),
            _event("audio", {"attachments": [{"type": "audio", "payload": {"url": "https://cdn/a.mp4"}}]}),
            _event("ok", {"text": "hola"}),
        ]
    )

    messages = FacebookPayloadParser().parse_all(data)

    assert [m.external_message_id for m in messages] == ["ok"]


def test_a_payload_that_is_not_from_a_page_yields_nothing() -> None:
    assert FacebookPayloadParser().parse_all({"object": "instagram", "entry": []}) == []
    assert FacebookPayloadParser().parse_all({"object": "page"}) == []
