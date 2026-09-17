"""Los términos de búsqueda que propone el modelo, normalizados antes de tocar el catálogo.

Lo que llega es un campo libre de un JSON generado: puede venir como lista, como cadena, vacío, con
espacios de sobra o directamente como un párrafo. Y el párrafo importa: el embedding de un texto
largo es un promedio que se desliza hacia el centro del catálogo, así que dejar pasar prosa donde
deben ir sustantivos empeora la búsqueda en vez de mejorarla.
"""

from app.use_cases.messages.search import MAX_TERMS_LENGTH, search_terms


def test_una_cadena_de_terminos_se_usa_tal_cual():
    assert search_terms({"search_terms": "cortinas opacas, té relajante"}) == "cortinas opacas, té relajante"


def test_una_lista_se_une_con_comas():
    assert search_terms({"search_terms": ["cortinas opacas", "té relajante"]}) == "cortinas opacas, té relajante"


def test_sin_campo_no_hay_terminos():
    assert search_terms({"mentioned_pillar": "sleep"}) is None
    assert search_terms({}) is None
    assert search_terms(None) is None


def test_lo_vacio_es_como_no_haberlo_dicho():
    """Un campo vacío no puede ganarle al mensaje de la persona: se busca con el mensaje."""
    assert search_terms({"search_terms": "   "}) is None
    assert search_terms({"search_terms": []}) is None
    assert search_terms({"search_terms": ".,;"}) is None


def test_un_valor_que_no_es_texto_se_ignora():
    assert search_terms({"search_terms": 42}) is None
    assert search_terms({"search_terms": {"a": 1}}) is None


def test_los_espacios_y_saltos_de_linea_se_aplanan():
    assert search_terms({"search_terms": "  pollo,\n  huevo\t "}) == "pollo, huevo"


def test_la_prosa_se_recorta():
    parrafo = "proteína en polvo, " * 40
    resultado = search_terms({"search_terms": parrafo})
    assert resultado is not None
    assert len(resultado) <= MAX_TERMS_LENGTH
