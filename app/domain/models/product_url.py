import re
from urllib.parse import quote

# Telegram, WhatsApp y Facebook descargan la imagen ellos mismos desde internet, así que solo
# sirven URLs absolutas http(s). Una ruta relativa como "/logo.webp" se ve perfecta en el sitio
# —el navegador la resuelve contra el origen— y hace que el canal rechace el envío completo: la
# recomendación se pierde sin que nadie se entere. Se descarta antes de llegar a la API.
_ABSOLUTE_URL_RE = re.compile(r"^https?://", re.IGNORECASE)


def resolve_image_url(*candidates: str | None, fallback: str) -> str:
    """Primera URL absoluta de las candidatas; si ninguna sirve, la imagen por defecto.

    El orden habitual es imagen del producto → logo del vendedor → imagen por defecto.
    """
    for candidate in candidates:
        if candidate and _ABSOLUTE_URL_RE.match(candidate.strip()):
            return candidate.strip()
    return fallback


def get_formatted_product_url(url: str | None, message: str) -> str | None:
    """Modifies a product URL to include a pre-filled message for WhatsApp or Telegram.

    If the URL is a WhatsApp catalog link (wa.me/p/ID/PHONE), it transforms it
    into a direct chat link (wa.me/PHONE) to support the 'text' parameter.
    """
    if not url:
        return url

    formatted_url = url

    # 1. Handle WhatsApp Catalog: https://wa.me/p/PRODUCT_ID/PHONE_NUMBER
    # We transform it into a direct chat link so we can append a message.
    if "wa.me/p/" in url:
        try:
            # Remove trailing slash and split
            parts = url.rstrip("/").split("/")
            # Expected pattern: https: (0), host (2), 'p' (3), ID (4), PHONE (5)
            # Actually parts might be ['', 'wa.me', 'p', '...', '...'] depending on leading slash
            # Better to just use a simple check
            if len(parts) >= 5:
                phone_number = parts[-1]
                if phone_number.isdigit():
                    formatted_url = f"https://wa.me/{phone_number}"
        except Exception:
            # Fallback to original if parsing fails
            pass

    # 2. Append pre-filled message for WhatsApp and Telegram
    is_whatsapp = "wa.me" in formatted_url or "api.whatsapp.com" in formatted_url
    is_telegram = "t.me" in formatted_url

    if (is_whatsapp or is_telegram) and "text=" not in formatted_url:
        separator = "&" if "?" in formatted_url else "?"
        return f"{formatted_url}{separator}text={quote(message)}"

    return formatted_url
