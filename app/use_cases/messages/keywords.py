"""Las palabras de un mensaje que sirven para buscar en el catálogo por texto.

Es el respaldo de cuando no hay embeddings (cuota agotada, proveedor caído): sin vector, lo único que
queda es comparar palabras contra títulos y descripciones. «Holaaa, vi tu publicación sobre pan de
masa madre» buscado entero no coincide con nada; `pan`, `masa`, `madre` sí.

Las palabras vacías son del idioma y de la forma de preguntar en un chat, no de ningún giro de
negocio, así que sirven igual para cualquier catálogo.
"""

import re
import unicodedata

# Comparadas sin acentos. Saludos, muletillas de chat y las formas de pedir o de referirse a una
# publicación: ninguna nombra un producto.
_STOPWORDS = frozenset(
    """
    hola holi buen buena buenas buenos dia dias tardes noches saludos que tal gracias porfa favor
    disculpa disculpe perdon oye oiga ola hey
    del los las una uno unos unas por para con sin sobre como cual cuales cuanto cuanta cuantos
    donde cuando este esta estos estas ese esa esos esas eso esto aqui alli muy mas menos tambien
    pero porque pues entonces solo algo alguno alguna todo toda todos todas otro otra otros otras
    mis tus sus nos les ese usted ustedes ella ellos
    tiene tienes tienen tendra tendras tendran hay habra queda quedan sigue siguen esta estan
    quiero quisiera queria busco buscaba necesito ocupo puedo puede pueden podria vende venden
    vendes manejas maneja manejan precio precios cuesta cuestan costo disponible disponibles
    informacion info pedir pedido comprar compra vi vio visto viste publicacion publicaciones post
    anuncio foto fotos imagen imagenes video producto productos
    """.split()  # noqa: SIM905 - ~200 palabras se leen mejor en bloque que como lista literal
)


def _strip_accents(word: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", word) if unicodedata.category(c) != "Mn")


def _collapse_repeats(word: str) -> str:
    """«holaaa» → «hola»: en un chat se alargan las letras y la palabra sigue siendo la misma."""
    return re.sub(r"(.)\1{2,}", r"\1", word)


def search_keywords(text: str) -> list[str]:
    """Las palabras con contenido, en minúsculas, sin repetir y con los acentos como se escribieron.

    Los acentos se conservan porque el catálogo los tiene («jabón»); para decidir si es una palabra
    vacía se compara sin ellos, para que «día» y «dia» cuenten igual.
    """
    keywords: list[str] = []
    for raw in re.findall(r"\w+", (text or "").lower()):
        word = _collapse_repeats(raw)
        if len(word) < 3 or word.isdigit() or _strip_accents(word) in _STOPWORDS:
            continue
        if word not in keywords:
            keywords.append(word)
    return keywords
