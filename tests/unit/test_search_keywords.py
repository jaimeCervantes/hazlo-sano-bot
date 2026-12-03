from app.use_cases.messages.keywords import search_keywords


def test_drops_greetings_fillers_and_post_references() -> None:
    assert search_keywords("Holaaa, vi tu publicación sobre pan de masa madre") == ["pan", "masa", "madre"]


def test_a_question_without_a_product_has_no_keywords() -> None:
    assert search_keywords("Hola buen día, disculpa tiene disponible?") == []


def test_keeps_accents_as_typed_and_lowercases() -> None:
    assert search_keywords("Quiero JABÓN de Avena") == ["jabón", "avena"]


def test_repeated_words_appear_once() -> None:
    assert search_keywords("miel, miel y más miel") == ["miel"]


def test_empty_text() -> None:
    assert search_keywords("") == []
