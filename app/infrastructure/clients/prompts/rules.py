"""Reglas del prompt que dependen del código, compartidas por todos los canales.

Van en el prompt de cada mensaje y no en la instrucción de sistema: esa vive en la tabla `prompts`, y lo
que dependa del código tiene que viajar con el código.
"""

from typing import Any


def code_rules(context: dict[str, Any] | None) -> str:
    image_count = len(context.get("image_refs") or []) if context else 0
    images_str = ""
    if image_count:
        images_str = f"""
        * **Attached images:** the user attached {image_count} image(s), sent right after this prompt. They are
          usually a screenshot of a social media post about a product. Identify the product shown (e.g. "pan de
          muerto"), put its name first in `entities.search_terms` and set `seeks_product: true`. If the user wrote
          no text, the image IS the question: they want to know if we have that product.
        """

    return f"""
        **Rules that override the above:**

        * If the user asks for a product or its availability WITHOUT naming it (e.g. "¿tiene disponible?",
          "¿cuánto cuesta?") and neither an attached image nor the last messages say which product, do NOT invent
          `search_terms`: set `entities.needs_product_name: true`, `entities.search_terms: []`, and make
          `response_text` a short, friendly question in the user's language asking which product they mean.
        {images_str}
    """
