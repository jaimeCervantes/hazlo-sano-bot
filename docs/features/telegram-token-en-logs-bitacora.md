# Bitácora — Telegram: las fallas se registran sin el token

## 2027-01-01 — Rebanada única

### Objetivo

Que ninguna falla al hablar con Telegram escriba el token del bot.

### Decisiones

- **Tipo de error y código HTTP, en vez de borrar el token del texto.** Es lo que ya hacía
  `TelegramImageFetcher`. Borrarlo obliga a acertar con todas las formas en que puede aparecer.
- **Se quita la traza de `send_message`.** Repetía el texto del error.
- **`TelegramPublisher` también.** Usa el mismo token y su `error` se guarda en la base. Ahí no llegaba a
  salir, porque no llama a `raise_for_status`; queda cubierto por si eso cambia.
- **El resto de `clients/social/` no cambia.** Ninguno llama a `raise_for_status`, y los errores de red de
  `httpx` no incluyen la URL: se provocaron ocho distintos contra servidores locales y ninguno la traía.

### Archivos

- `app/infrastructure/clients/http_errors.py` (nuevo)
- `app/infrastructure/clients/telegram.py`
- `app/infrastructure/clients/social/telegram.py`
- `tests/unit/test_telegram_token_logs.py` (nuevo)

### Validación

- Rojo antes del cambio: 10 de las 11 pruebas nuevas fallaban. La otra protege el motivo que da Telegram.
- **Mutación:** se deshizo el arreglo en cada uno de los 8 sitios, uno a la vez, y siempre falló alguna prueba.
- `uv run pytest --ignore=tests/test_search_golden.py`: 267 pasan. Las de `test_search_golden.py` no se
  corrieron, porque consultan la base compartida.
- `ruff check`: los mismos 5 errores de antes, todos en la migración `b2e05c09c374`.
- `ruff format --check`: los mismos 18 archivos de antes. `telegram.py` ya era uno; no se reformateó entero
  para no mezclarlo con este cambio.

### Recap

Telegram puede fallar de cualquier forma y el registro dice qué pasó sin mostrar el token.

### Próximos pasos (opciones)

1. Formatear los 18 archivos en un commit aparte.
