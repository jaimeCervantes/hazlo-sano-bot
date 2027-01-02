# Telegram: las fallas se registran sin el token

> **Estado:** implementado (2027-01-01).
> Bitácora en `telegram-token-en-logs-bitacora.md`.

## Contexto

- **Problem:** la API de Telegram lleva el token del bot en la ruta, y el texto de un
  `httpx.HTTPStatusError` incluye la URL completa. Registrar ese texto registra el token.
- **Savings:** no tener que revocar y cambiar el token cada vez que Telegram rechaza un envío.
- **Why:** quien tiene el token puede leer y escribir como el bot.

## Regla

Ningún registro ni resultado guardado lleva el texto de un `httpx.HTTPError` de Telegram, ni su traza.
Se escribe el tipo de error y, si hubo respuesta, su código: `HTTPStatusError (HTTP 400)`, `ReadTimeout`.
Lo hace `describe_http_error`, en `app/infrastructure/clients/http_errors.py`.

## Rebanada única

**Alcance.** `TelegramClient`, que contesta a la gente, y `TelegramPublisher`, que publica en el canal.

**Criterios de aceptación.**

1. Si Telegram rechaza un envío, el registro dice el código HTTP y no contiene el token.
2. Si falla la red, el registro dice el tipo de error y no contiene el token.
3. Una publicación fallida no guarda el token en `error`, y sigue diciendo el motivo que dio Telegram.

**Sin `.feature`.** Es una regresión de los adaptadores que no cambia lo que ve la gente. La describen las
pruebas de `tests/unit/test_telegram_token_logs.py`, que usan un token falso y lo buscan en los registros.
