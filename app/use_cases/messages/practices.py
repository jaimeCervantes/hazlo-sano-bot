import logging

from app.domain.models.practice import Practice
from app.domain.ports import repositories, services

logger = logging.getLogger(__name__)

# Cuántas prácticas se ofrecen de una vez. **Una.**
#
# Ofrecer tres es ofrecer una decisión, y quien escribe «no puedo dormir» a las once de la noche no
# quiere elegir: quiere algo que hacer. Es la misma razón por la que cada pilar tiene un solo ritual
# y no cuatro, y por la que la portada dice «elige una práctica» en singular.
_PRACTICES_PER_ANSWER = 1

# Por encima de esta distancia coseno, la práctica más cercana no habla de lo que se preguntó.
#
# Sin umbral, «¿a qué hora abren?» devuelve la práctica menos lejana de las cuarenta y cinco y la
# presenta como si viniera a cuento. Contestar de más es peor que no contestar: el prompt ya manda
# usar la guía de ayuda cuando el mensaje no va de los cuatro pilares.
_MAX_DISTANCE = 0.45

# El cierre de todo mensaje de consejo. Antes el catálogo se buscaba solo, sin preguntar; ahora
# queda pendiente de que la persona diga que sí.
_ASK_ABOUT_PRODUCTS = (
    "¿Buscamos juntos productos o servicios cerca de ti para esto? Contéstame *sí* y te muestro opciones. 🔎"
)


class PracticeAdvisor:
    """Convierte una intención de pilar en una práctica concreta con su evidencia.

    Es lo que este backend no podía hacer. Sus `product_related_intents` **son** los cuatro pilares,
    y 69 de sus 92 sesiones pidieron uno; en las 69 lo único disponible fue una búsqueda de
    productos. Su instrucción de sistema le ordena apoyarse en conocimiento científico y no tenía ni
    un estudio a mano.

    **No sustituye al catálogo, lo ordena.** Primero qué hacer, después qué hay cerca para hacerlo —
    la misma composición que el sitio ya hace en la sección local de cada pilar, y que en el chat
    salía sin la primera mitad.
    """

    def __init__(
        self,
        practice_repo: repositories.PracticeRepository,
        embedding_service: services.EmbeddingService,
    ):
        self.practice_repo = practice_repo
        self.embedding_service = embedding_service

    async def advise(self, query: str, intent_name: str, locale: str = "es") -> Practice | None:
        """La práctica que responde a este mensaje, o None si no hay ninguna que venga a cuento.

        Devolver None es una respuesta legítima y frecuente: el pilar puede no reconocerse, la
        consulta puede no parecerse a nada del catálogo, o los embeddings pueden no estar sembrados
        todavía. En los tres casos el bot sigue con lo que ya hacía; que la práctica falte degrada la
        respuesta, no la rompe.
        """
        pillar_key = await self.practice_repo.pillar_for_intent(intent_name)
        if pillar_key is None:
            # No es una intención de pilar: «Find product or service» y las de conversación.
            return None

        try:
            embedding = await self.embedding_service.generate_embedding(query)
            practices = await self.practice_repo.recommend(
                embedding,
                locale=locale,
                pillar_key=pillar_key,
                threshold=_MAX_DISTANCE,
                limit=_PRACTICES_PER_ANSWER,
            )
        except Exception as error:  # noqa: BLE001 - el consejo es opcional; el catálogo no debe caer con él
            logger.warning("No se pudo recomendar una práctica: %s", error)
            return None

        if not practices:
            logger.info("Ninguna práctica de '%s' bajo el umbral para: %s", pillar_key, query)
            return None
        return practices[0]


def format_practice(practice: Practice) -> str:
    """El mensaje de una práctica, en el Markdown que acepta Telegram.

    El orden no es decorativo: **cuándo** va antes que **qué**. Quien pregunta no sabe todavía cómo
    se llama lo que necesita; lo que puede reconocer es el momento de su día.

    La advertencia va siempre que exista y va al final, donde se lee. Y los estudios van con título
    y año, no como una URL suelta: la instrucción de sistema pide apoyarse en conocimiento
    científico, y una lista de enlaces crudos no es apoyarse, es citar de adorno.
    """
    lines = [f"*{practice.title}*", "", practice.summary]

    if practice.cue:
        lines += ["", f"🕒 *Cuándo:* {practice.cue}"]
    if practice.minimum:
        lines += ["", f"✅ *Con esto ya cuenta:* {practice.minimum}"]
    if practice.how_to:
        lines += ["", practice.how_to]

    if practice.studies:
        lines += ["", "📄 *En qué se apoya:*"]
        for study in practice.studies:
            name = study.title or study.doi
            year = f" ({study.year})" if study.year else ""
            lines.append(f"• {name}{year} — {study.url}")

    if practice.safety_note:
        lines += ["", f"_{practice.safety_note}_"]

    return "\n".join(lines)


def compose_advice_message(response_text: str | None, practice: Practice | None) -> str:
    """El consejo y su estudio en un solo mensaje, sin imponer el catálogo.

    Antes salían en dos mensajes separados —consejo, luego práctica— y el catálogo se buscaba
    solo en el mismo turno. Aquí van juntos y la búsqueda de productos queda pendiente de que la
    persona diga que sí.
    """
    parts = [text for text in (response_text, format_practice(practice) if practice else None) if text]
    parts.append(_ASK_ABOUT_PRODUCTS)
    return "\n\n".join(parts)
