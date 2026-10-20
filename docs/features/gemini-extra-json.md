# Fix — Gemini devuelve datos extra después del JSON

## Contexto

- **Problema:** probando el bot desplegado en Telegram (2026-10-20), todas las respuestas
  salían genéricas. Gemini contestaba `200 OK`, pero `json.loads` fallaba con
  `JSONDecodeError: Extra data` porque el modelo (`gemini-3.1-flash-lite-preview`) mandaba un
  objeto JSON válido seguido de más contenido. El `except` mandaba todo al
  `StubIntentResolver` → `intent: unknown (confidence: 0.00)`.
- **Ahorro:** el bot vuelve a entender a los usuarios; se evitan conversaciones perdidas y
  depuración manual de logs.
- **Por qué:** el resolver de intención es la entrada de todo el flujo de mensajes.

## Slices

1. **Slice 1 (actual):** tomar el primer valor JSON de la respuesta e ignorar lo que siga,
   registrando un `warning` con el sobrante para poder ver qué manda Gemini.
   - Criterios de aceptación:
     - Un objeto válido seguido de otro objeto o de texto suelto se interpreta con el primer objeto.
     - Una respuesta sin JSON sigue cayendo al `StubIntentResolver`.
2. **Siguiente (opcional):** declarar `response_schema` en el `config` de `generate_content` para
   que Gemini quede obligado a devolver un único objeto con la forma esperada.

## Gherkin

Se omite el `.feature`: es una regresión unitaria del adaptador de Gemini sin flujo de negocio
nuevo. La cubren los tests de `tests/unit/test_gemini_resolver.py`.
