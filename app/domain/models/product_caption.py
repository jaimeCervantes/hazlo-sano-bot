"""El pie de foto de una ficha de producto, recortado a lo que el canal acepta.

Telegram y WhatsApp limitan el caption de una imagen a 1024 caracteres, y pasarse no recorta nada:
el canal rechaza el envío entero con un 400. En Telegram eso significaba que la ficha caía al
camino de texto y **llegaba sin foto** — le pasaba a 66 de los 417 productos a la venta, que eran
justo los mejor descritos. WhatsApp sí recortaba, pero con un `caption[:1024]` aplicado después de
pegar el enlace de compra, así que en esos mismos productos el enlace era lo primero en perderse.

De todo lo que lleva la ficha, la descripción es lo único prescindible: el nombre dice qué es, el
precio es el dato por el que se manda, y el enlace lleva a la descripción completa. Así que es la
descripción la que cede espacio.
"""

# El mismo número en los dos canales, que es la única razón por la que este módulo es uno solo.
CAPTION_LIMIT = 1024

_ELLIPSIS = "…"


def fit_caption(head: str, description: str, tail: str, limit: int = CAPTION_LIMIT) -> str:
    """`head` + la descripción que quepa + `tail`, sin pasar de `limit` caracteres.

    `head` y `tail` son lo que no se negocia (la entradilla con el nombre, y el precio con su
    enlace). Si ni eso cabe —un nombre de producto absurdamente largo—, se recorta el conjunto:
    más vale una ficha mocha que un envío rechazado, que es lo que hacía perder la foto.
    """
    if len(head) + len(description) + len(tail) <= limit:
        return head + description + tail

    # El corte cae dentro de la descripción y se lleva su salto de línea final, así que el precio
    # acabaría pegado al texto: «...ayudar…*Precio: $160.00*». Se reserva sitio para devolverlo.
    cierre = "\n" if description.endswith("\n") else ""

    espacio = limit - len(head) - len(tail) - len(_ELLIPSIS) - len(cierre)
    if espacio <= 0:
        return (head + description + tail)[:limit]

    return head + _recortar(description, espacio) + cierre + tail


def _recortar(texto: str, espacio: int) -> str:
    """Los primeros `espacio` caracteres, cortando por un espacio para no partir una palabra.

    Sin esto quedan cosas como «miel multiflora orgánic…», que parecen un error de datos y no un
    texto recortado. Si no hay ningún espacio donde volver —una sola palabra kilométrica—, se corta
    en seco: es preferible a devolver solo los puntos suspensivos.
    """
    recorte = texto[:espacio]
    corte = recorte.rfind(" ")
    if corte > 0:
        recorte = recorte[:corte]
    return recorte.rstrip() + _ELLIPSIS
