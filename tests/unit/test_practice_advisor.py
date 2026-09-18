import uuid
from unittest.mock import AsyncMock

import pytest

from app.domain.models.practice import Practice, Study
from app.use_cases.messages.practices import PracticeAdvisor, compose_advice_message, format_practice


def _practice(**overrides) -> Practice:
    """La descarga mental: la práctica cuyo vínculo con su estudio está mejor documentado."""
    data = {
        "id": uuid.uuid4(),
        "key": "sleep-mental-unload",
        "pillar_key": "sleep",
        "title": "La descarga mental",
        "summary": (
            "Escribir cinco minutos lo que queda pendiente hace dormirse antes que escribir lo "
            "que ya se hizo, medido con polisomnografía."
        ),
        "cue": "Justo antes de lavarte los dientes para acostarte.",
        "minimum": "Tres renglones bastan.",
        "how_to": "Anota en papel los pendientes de mañana y lo que te da vueltas.",
        "safety_note": "Si el insomnio se sostiene en el tiempo, consúltalo con profesionales.",
        "studies": [
            Study(
                doi="10.1037/xge0000374",
                title="The effects of bedtime writing on difficulty falling asleep",
                journal="Journal of Experimental Psychology: General",
                year=2018,
            )
        ],
    }
    data.update(overrides)
    return Practice(**data)


def _advisor(pillar: str | None = "sleep", practices: list[Practice] | None = None):
    repo = AsyncMock()
    repo.pillar_for_intent.return_value = pillar
    repo.recommend.return_value = practices if practices is not None else [_practice()]
    embeddings = AsyncMock()
    embeddings.generate_embedding.return_value = [0.0] * 768
    return PracticeAdvisor(practice_repo=repo, embedding_service=embeddings), repo


@pytest.mark.asyncio
async def test_resuelve_el_pilar_por_la_base_y_no_por_una_lista():
    """La equivalencia intención→pilar vivía en tres sitios que no se conocían."""
    advisor, repo = _advisor()

    await advisor.advise(query="no puedo dormir", intent_name="Sleep and rest")

    repo.pillar_for_intent.assert_awaited_once_with("Sleep and rest")
    assert repo.recommend.await_args.kwargs["pillar_key"] == "sleep"


@pytest.mark.asyncio
async def test_una_intencion_que_no_es_de_pilar_no_gasta_un_embedding():
    advisor, repo = _advisor(pillar=None)

    assert await advisor.advise(query="¿tienen pan?", intent_name="Find product or service") is None
    repo.recommend.assert_not_awaited()


@pytest.mark.asyncio
async def test_ofrece_una_sola_practica():
    """Quien escribe a las once de la noche no quiere elegir: quiere algo que hacer."""
    advisor, repo = _advisor()

    await advisor.advise(query="no puedo dormir", intent_name="Sleep and rest")

    assert repo.recommend.await_args.kwargs["limit"] == 1


@pytest.mark.asyncio
async def test_pide_un_umbral_para_no_contestar_de_mas():
    """Sin umbral, «¿a qué hora abren?» devolvería la menos lejana de las 45 como si viniera a cuento."""
    advisor, repo = _advisor()

    await advisor.advise(query="hola", intent_name="Sleep and rest")

    assert repo.recommend.await_args.kwargs["threshold"] is not None


@pytest.mark.asyncio
async def test_sin_practica_bajo_el_umbral_devuelve_none():
    advisor, _ = _advisor(practices=[])

    assert await advisor.advise(query="hola", intent_name="Sleep and rest") is None


@pytest.mark.asyncio
async def test_un_fallo_del_catalogo_no_tumba_la_respuesta():
    """El consejo es opcional; que falte degrada la respuesta y no la rompe."""
    repo = AsyncMock()
    repo.pillar_for_intent.return_value = "sleep"
    repo.recommend.side_effect = RuntimeError("la base no responde")
    embeddings = AsyncMock()
    embeddings.generate_embedding.return_value = [0.0] * 768

    advisor = PracticeAdvisor(practice_repo=repo, embedding_service=embeddings)

    assert await advisor.advise(query="no puedo dormir", intent_name="Sleep and rest") is None


class TestFormatoDelMensaje:
    def test_el_cuando_va_antes_que_el_como(self):
        """Quien pregunta no sabe cómo se llama lo que necesita; reconoce el momento de su día."""
        texto = format_practice(_practice())

        assert texto.index("Cuándo") < texto.index("Anota en papel")

    def test_cita_el_estudio_con_su_nombre_y_su_ano(self):
        texto = format_practice(_practice())

        assert "bedtime writing" in texto
        assert "(2018)" in texto
        assert "https://doi.org/10.1037/xge0000374" in texto

    def test_un_estudio_sin_titulo_se_cita_por_su_doi_sin_perder_el_enlace(self):
        texto = format_practice(_practice(studies=[Study(doi="10.36283//ziun-pjmd14-3/001")]))

        assert "10.36283//ziun-pjmd14-3/001" in texto
        assert "https://doi.org/10.36283//ziun-pjmd14-3/001" in texto

    def test_la_advertencia_viaja_siempre_con_la_practica(self):
        """En un chat la práctica llega sola, sin el artículo que en el sitio le da contexto."""
        texto = format_practice(_practice())

        assert "consúltalo con profesionales" in texto

    def test_una_practica_sin_evidencia_no_finge_tenerla(self):
        texto = format_practice(_practice(studies=[]))

        assert "En qué se apoya" not in texto


class TestComposeAdviceMessage:
    """docs/features/product-vs-advice-intent.md: consejo y estudio en un solo mensaje."""

    def test_combina_el_consejo_y_la_practica_en_un_solo_mensaje(self):
        texto = compose_advice_message("Duerme 8 horas.", _practice())

        assert "Duerme 8 horas." in texto
        assert "La descarga mental" in texto
        assert "bedtime writing" in texto

    def test_termina_preguntando_por_productos_o_servicios_cercanos(self):
        texto = compose_advice_message("Duerme 8 horas.", _practice())

        assert "productos o servicios cerca" in texto.lower()
        assert texto.index("La descarga mental") < texto.lower().index("productos o servicios cerca")

    def test_sin_practica_degrada_al_consejo_solo_con_la_misma_pregunta(self):
        texto = compose_advice_message("Duerme 8 horas.", None)

        assert "Duerme 8 horas." in texto
        assert "productos o servicios cerca" in texto.lower()
        assert "descarga mental" not in texto.lower()
