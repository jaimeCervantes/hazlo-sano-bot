"""La oferta de catálogo: preguntar antes de recomendar productos.

Hasta ahora, una consulta de pilar terminaba en un volcado de fichas que nadie pidió. La
conversación empezaba en consejo y acababa en venta. Aquí vive lo que hace falta para convertir ese
volcado en una pregunta: cómo se redacta, cómo se acepta y cuánto vive sin contestar.

El patrón no es nuevo en este bot: «¿Te gustaría ver más opciones?» ya pregunta antes de paginar el
catálogo, y se responde con un botón. Esto es lo mismo un paso antes.
"""

import re
import unicodedata
from datetime import timedelta

# El `callback_data` del botón de Telegram, hermano de `more_recommendations`.
OFFER_CALLBACK = "search_products"

OFFER_BUTTON_TITLE = "🔎 Sí, busca"

# Una oferta vive lo mismo que la sesión de recomendación que ya existe. Es la misma conversación:
# si esa ventana se cerró, un «sí» de hoy no debe reabrir una búsqueda de anoche.
OFFER_TTL = timedelta(hours=1)

# Los síes de siempre, sin acentos porque el texto se normaliza antes de comparar.
_AFFIRMATIVE_WORDS = frozenset(
    {
        "si",
        "sii",
        "siii",
        "sip",
        "simon",
        "claro",
        "dale",
        "ok",
        "oka",
        "okey",
        "okay",
        "va",
        "vale",
        "sale",
        "busca",
        "buscar",
        "porfa",
        "porfavor",
        "yes",
        "yep",
        "please",
    }
)

# Un «no» en la frase la descarta entera. Sin esto, «si no me late» contaría como un sí porque lleva
# la palabra «si» dentro.
_NEGATIVE_WORDS = frozenset({"no", "nel", "nop", "nope", "nunca", "tampoco", "luego", "despues"})

# Un sí es corto. Más de cuatro palabras ya no es una respuesta a la oferta, es otra consulta que
# casualmente empieza con «claro».
_MAX_AFFIRMATIVE_WORDS = 4

# La intención con la que el modelo clasifica un sí que ninguna lista de palabras va a cubrir
# («de acuerdo», «me parece bien»).
CONFIRMATION_INTENT = "Confirmation"


def build_offer_text(has_location: bool) -> str:
    """El mensaje que ofrece buscar, en el Markdown que aceptan los tres canales.

    Lleva la instrucción de responder aunque en Telegram haya botón: el botón es el camino corto,
    no el único, y en WhatsApp y Facebook `send_options_message` degrada a texto y escribir es lo
    único que se puede hacer.

    La ubicación solo se menciona a quien no la ha compartido. A quien ya la compartió, pedírsela
    otra vez es ruido — y la búsqueda cercana ya está ocurriendo.
    """
    lines = [
        "🔎 ¿Te ayudo a buscar productos y servicios para esto?",
        "",
        "Responde *sí* y te muestro lo que haya.",
    ]
    if not has_location:
        lines += ["", "Si compartes tu ubicación 📍, priorizo lo que esté cerca de ti."]
    return "\n".join(lines)


def is_affirmative(text: str) -> bool:
    """Si este mensaje es un sí, y no una consulta nueva que empieza parecido."""
    words = _words(text)
    if not words or len(words) > _MAX_AFFIRMATIVE_WORDS:
        return False
    if any(word in _NEGATIVE_WORDS for word in words):
        return False
    return any(word in _AFFIRMATIVE_WORDS for word in words)


def _words(text: str) -> list[str]:
    """Las palabras del mensaje en minúsculas y sin acentos: «Sí,» y «si» son el mismo sí."""
    normalized = unicodedata.normalize("NFD", text.lower())
    unaccented = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return re.findall(r"[a-z]+", unaccented)
