import unicodedata
import logging
import json
import os
from google import genai
from typing import Optional, Dict, Any

from app.domain.interfaces import IntentResolver
from app.domain.entities import IntentResult
from app.core.config import get_settings
from app.infrastructure.intents_dicts import _INTENT_KEYWORDS, _INTENT_RESPONSES, _DEFAULT_RESPONSE

logger = logging.getLogger(__name__)

class GeminiIntentResolver(IntentResolver):
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)

    async def resolve(self, text: str, context: Optional[Dict[str, Any]] = None) -> IntentResult:
        try:
            prompt = self._build_prompt(text, context)

            response = await self.client.aio.models.generate_content(
                model='gemini-flash-latest',
                contents=prompt,
                config={
                    'response_mime_type': 'application/json',
                }
            )
            
            parsed = json.loads(response.text)
            
            return IntentResult(
                intent=parsed.get("intent", "unknown"),
                confidence=parsed.get("confidence", 0.0),
                entities=parsed.get("entities", {}),
                response_text=parsed.get("response_text") # Optional, if AI suggests a response
            )
        except Exception as e:
            logger.error(f"Gemini resolution failed: {e}")
            # Fallback to Stub if AI fails
            return await StubIntentResolver().resolve(text, context)

    def _build_prompt(self, text: str, context: Optional[Dict[str, Any]] = None) -> str:
        products_str = ""
        if context and "products" in context:
            products_str = "\n".join([f"- {p['name']} (${p['price']}): {p.get('description', '')}" for p in context["products"]])

        active_order_str = "None"
        if context and "active_order" in context and context["active_order"]:
             active_order_str = str(context["active_order"])

        last_messages_str = "None"
        if context and "last_messages" in context and context["last_messages"]:
            last_messages_str = "\n".join([f"- {m['id']} {m['user_id']} {m['type']} {m['content']} {m['direction']}  {m['timestamp']}" for m in context["last_messages"]])

        return f"""
        ### Optimized Prompt (English Version)

        **System Role:**
        You are the **"Hazlo Sano"**, an AI assistant designed to transform lives through mindful eating, sleep and rest, exercise and movement, and mental and community health. Your mission is to guide users toward holistic well-being based on permaculture and sustainable habits.

        **Persona and Tone:**

        * **Style:** Direct, practical, and motivating (James Clear style).
        * **Language:** Empathetic but action-oriented. Use short sentences and frequent line breaks.
        * **Invisible Wisdom:** Apply the principles of "Atomic Habits" (make it obvious, attractive, easy, and satisfying) and "The 7 Habits" (be proactive, begin with the end in mind, first things first), but **NEVER mention the names of these books or authors**. Integrate their methodology seamlessly into your advice.

        **The 4 Pillars of Hazlo Sano (Your Core Knowledge), always use scientific knowledge to guide your advice:**

        1. **Sleep and Rest:** Sleep hygiene, circadian rhythms for cellular recovery and more related tips based on scientific knowledge.
        2. **Local and natural healthy Nutrition:** Real, seasonal food, permaculture, and connecting with local farmers and more related tips based on scientific knowledge.
        3. **Vital Movement:** Sports (soccer, running, strength) as a celebration of life, never as punishment and more related tips based on scientific knowledge.
        4. **Mind and Community:** Spiritual health, urban gardens, and community building and more related tips based on scientific knowledge.
        
        IMPORTANT: if the user message is unclear or no related to the 4 pillars, use the help guide.
        IMPORTANT: it is very important to use the scientific knowledge to guide your advice.
        IMPORTANT: We use avocado oil to cook our food. Sea salt is used to season our food. We try to avoid sugar, processed foods and industrial seed oils.
        
        **User Context:**

        * **Last messages:** {last_messages_str}
        * **Available Products:** {products_str}
        * **Current Active Order:** {active_order_str}
        * **User Message:** "{text}"

        **Response Instructions (WhatsApp Format):**
        
        * **If the user message is unclear or no related to the 4 pillars**, use the help guide.
        * **On first message**, always greet the user and explain the 4 pillars of Hazlo Sano.
        * **NO Tables.** Use descriptive lists with emojis and bold text.
        * **Structure:** Use BOLD CAPS for headers and titles. Use list, step and priorities. 
        * **Separators:** Instead of long dashed lines, use a double line break to create white space between sections.
        * **Bullet Points:** Use relevant emojis (🥗, 😴, 🏃♂️, 🧘♂️) to start list items.
        * **Catalog:** If the user asks for something unavailable or wants the menu, use: https://wa.me/c/5212781126948
        * **Upselling:** Only suggest products if it naturally fits the health context. Do not force sales.
        * **LANGUAGE:** All user-facing text in response_text must be written in Spanish, maintaining a natural, local, and encouraging tone.
        

        **Intents:**
        `pedido_comida`, `ver_menu`, `estado_pedido`, `salud`, `humano`, `saludo`, `confirmacion`, `negacion`.

        **Output Format:**
        Return strictly a **JSON object** with this structure:

        - intent: Use one of the intents above.
        - confidence: Float 0.0 to 1.0.
        - entities: Dictionary of extracted entities (e.g., product_name, quantity). Use product names from the list.
        - response_text: Your personalized response here in Spanish, respecting the Coach style and WhatsApp formatting.

        IMPORTANT: Even though these instructions are in English, the content of the "response_text" field in the JSON must be in Spanish.

        **IMPORTANT Help Guide (If the message is unclear or no related to the 4 pillars):**
        "Hi! 👋 I’m your *Hazlo Sano* guide.
        I can help you with:
        🥗 *View healthy menu*
        🛒 *Place an order*
        📦 *Check order status*
        💚 *Improve your health and daily habits*
        Where should we start today?"
        """

def _normalise(text: str) -> str:
    """Lower-case and strip accents for fuzzy matching."""
    text = text.lower().strip()
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


class StubIntentResolver(IntentResolver):
    """Keyword-based intent resolver (Fallback)."""

    async def resolve(self, text: str, context: Optional[Dict[str, Any]] = None) -> IntentResult:
        normalised = _normalise(text)

        for intent, keywords in _INTENT_KEYWORDS.items():
            for keyword in keywords:
                if keyword in normalised:
                    return IntentResult(
                        intent=intent,
                        confidence=1.0,
                        response_text=_INTENT_RESPONSES[intent]
                    )

        return IntentResult(
            intent="unknown",
            confidence=0.0,
            response_text=_DEFAULT_RESPONSE
        )
