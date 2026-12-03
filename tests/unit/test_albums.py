"""La espera que junta las fotos de un álbum en un solo mensaje."""

import asyncio
import logging

import pytest

from app.domain.models.message import IncomingMessage, MessageChannel
from app.use_cases.messages.albums import AlbumCollector


def _photo(message_id: str, text: str = "", album_id: str = "album-1", sender_id: str = "555") -> IncomingMessage:
    return IncomingMessage(
        channel=MessageChannel.TELEGRAM,
        sender_id=sender_id,
        sender_name="Ana",
        text=text,
        external_message_id=message_id,
        image_refs=[f"file-{message_id}"],
        album_id=album_id,
    )


async def _collect_all(collector: AlbumCollector, photos: list[IncomingMessage]) -> list[IncomingMessage]:
    results = await asyncio.gather(*(collector.collect(photo) for photo in photos))
    return [album for album in results if album is not None]


async def test_the_photos_of_an_album_become_one_message() -> None:
    albums = await _collect_all(
        AlbumCollector(wait_s=0.01), [_photo("10"), _photo("11", "¿tienen estos?"), _photo("12")]
    )

    assert len(albums) == 1
    album = albums[0]
    assert album.text == "¿tienen estos?"
    assert album.image_refs == ["file-10", "file-11", "file-12"]
    # El mensaje del álbum se registra con el id de su primera foto.
    assert album.external_message_id == "10"


async def test_the_photos_keep_their_order_even_if_they_arrive_out_of_order() -> None:
    albums = await _collect_all(AlbumCollector(wait_s=0.01), [_photo("10"), _photo("9"), _photo("11")])

    assert albums[0].image_refs == ["file-9", "file-10", "file-11"]
    assert albums[0].external_message_id == "9"


async def test_two_albums_do_not_mix() -> None:
    collector = AlbumCollector(wait_s=0.01)
    photos = [
        _photo("1", album_id="album-1"),
        _photo("2", album_id="album-2"),
        _photo("3", album_id="album-1"),
        # Otra persona con un `media_group_id` igual: Telegram no promete que sean únicos entre chats.
        _photo("4", album_id="album-1", sender_id="777"),
    ]

    albums = await _collect_all(collector, photos)

    assert sorted(a.image_refs for a in albums) == [["file-1", "file-3"], ["file-2"], ["file-4"]]


async def test_a_photo_that_arrives_after_the_album_was_answered_is_dropped(caplog: pytest.LogCaptureFixture) -> None:
    collector = AlbumCollector(wait_s=0.01)
    first = await _collect_all(collector, [_photo("10"), _photo("11")])

    with caplog.at_level(logging.INFO):
        late = await collector.collect(_photo("12"))

    assert len(first) == 1
    assert late is None
    assert "12" in caplog.text


async def test_a_message_without_album_passes_through_untouched() -> None:
    photo = _photo("20", album_id=None)

    assert await AlbumCollector(wait_s=10).collect(photo) is photo
