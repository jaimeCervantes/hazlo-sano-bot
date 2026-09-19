"""El pie de foto cabe en lo que el canal acepta, y lo que se sacrifica es la descripción.

Telegram y WhatsApp limitan el caption de una imagen a 1024 caracteres. Pasarse no recorta el
mensaje: hace que el canal rechace el envío entero con un 400, y entonces la ficha llega sin foto
—o no llega. Era el caso de 66 de los 417 productos a la venta, justamente los mejor descritos.
"""

import pytest

from app.domain.models.product_caption import CAPTION_LIMIT, fit_caption


def test_lo_que_cabe_pasa_intacto():
    """El caso normal no debe notarse: la inmensa mayoría de las fichas ya cabían."""
    resultado = fit_caption("Mira esto:\n*Jugo Verde*\n", "Jugo de apio y nopal.\n", "*Precio: $45.00*\n")

    assert resultado == "Mira esto:\n*Jugo Verde*\n" + "Jugo de apio y nopal.\n" + "*Precio: $45.00*\n"


def test_la_descripcion_larga_se_recorta_hasta_caber():
    resultado = fit_caption("cabecera\n", "palabra " * 500, "*Precio: $99.00*\n")

    assert len(resultado) <= CAPTION_LIMIT


def test_el_precio_sobrevive_al_recorte():
    """Lo que no puede perderse es el precio: es el dato por el que se manda la ficha."""
    resultado = fit_caption("cabecera\n", "x" * 5000, "*Precio: $99.00*\n")

    assert resultado.startswith("cabecera\n")
    assert resultado.endswith("*Precio: $99.00*\n")


def test_el_recorte_se_ve():
    """Quien lee tiene que saber que hay más texto, no creer que la descripción acaba ahí."""
    resultado = fit_caption("cabecera\n", "x" * 5000, "fin")

    assert "…" in resultado


def test_sin_descripcion_no_deja_hueco():
    resultado = fit_caption("cabecera\n", "", "*Precio: $10.00*\n")

    assert resultado == "cabecera\n*Precio: $10.00*\n"


def test_no_parte_una_palabra_por_la_mitad():
    """Cortar en seco deja cosas como 'orgánic…'. Se retrocede al espacio anterior."""
    resultado = fit_caption("", "cortinas opacas para dormir mejor " * 60, "", limit=100)

    recortado = resultado.rstrip("…").rstrip()
    assert not recortado or recortado.endswith(("cortinas", "opacas", "para", "dormir", "mejor"))


def test_si_ni_la_cabecera_cabe_igual_se_respeta_el_limite():
    """Un nombre de producto absurdamente largo no puede tumbar el envío igual que antes."""
    resultado = fit_caption("c" * 3000, "descripcion", "*Precio: $1.00*\n")

    assert len(resultado) <= CAPTION_LIMIT


@pytest.mark.parametrize("largo", [0, 1, 1023, 1024, 1025, 4000])
def test_nunca_se_pasa_del_limite(largo):
    resultado = fit_caption("cabecera\n", "d" * largo, "*Precio: $5.00*\n")

    assert len(resultado) <= CAPTION_LIMIT


def test_el_recorte_conserva_el_salto_de_linea_final():
    """Sin esto el precio queda pegado a la descripción: «...ayudar…*Precio: $160.00*».

    El corte cae dentro de la descripción y se lleva por delante su «\n», así que las dos cosas
    acaban en el mismo renglón. Se ve mal y confunde el precio con el texto.
    """
    resultado = fit_caption("cabecera\n", "x" * 5000 + "\n", "*Precio: $160.00*\n")

    assert "…\n*Precio:" in resultado
    assert len(resultado) <= CAPTION_LIMIT


def test_sin_salto_al_final_no_se_inventa_uno():
    resultado = fit_caption("", "y" * 5000, "FIN", limit=50)

    assert resultado.endswith("…FIN")
