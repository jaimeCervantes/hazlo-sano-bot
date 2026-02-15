
# ---------------------------------------------------------------------------
# Keywords (Same as before, adapted for Stub)
# ---------------------------------------------------------------------------
_INTENT_KEYWORDS: dict[str, list[str]] = {
    "ver_menu": [
        "menu", "carta","🥗",
        "que tienen", "que ofrecen", "que tienes",
        "que hay", "que venden",
        "opciones", "platillos", "productos",
        "que puedo pedir", "ver opciones", "que tienes de comer"
    ],
    "pedido_comida": [
        "🛒", "pedir", "pedido", "ordenar", "orden",
        "quiero", "quisiera", "me das", "dame",
        "me pones", "necesito", "agregar",
        "comprar", "llevar", "para llevar",
        "bowl", "ensalada", "jugo", "smoothie",
        "wrap", "snack",
    ],
    "estado_pedido": [
        "📦", "donde esta", "donde va",
        "ya viene", "cuanto falta",
        "mi pedido", "mi orden",
        "rastrear", "rastreo", "tracking",
        "ya llega", "en camino",
    ],
    "salud": [
        "💚", "salud", "saludable", "sano",
        "nutricion", "calorias",
        "dieta", "alimentacion",
        "ejercicio", "actividad fisica",
        "dormir", "sueno", "descanso",
        "habito", "habitos",
        "consejo", "recomendacion",
        "tip", "tips", "mente", "espiritu",
        "bienestar", "vitaminas", "proteina",
    ],
    "humano": [
        "agente", "humano", "persona",
        "hablar con alguien", "asesor",
        "operador", "ayuda real",
        "no entiendes", "no me entiendes",
        "quiero hablar", "comunicarme",
    ],
    "saludo": [
        "hola", "buenos dias",
        "buenas tardes", "buenas noches", "buenas",
        "hey", "que tal", "que onda",
        "como estas", "saludos", "buen dia",
    ],
}


_INTENT_RESPONSES: dict[str, str] = {
    "ver_menu": (
        "🥗 *Menú HazloSano*\n\n"
        "Aquí tienes nuestras opciones. https://wa.me/c/5212781126948 ¿Qué se te antoja hoy?"
    ),
    "pedido_comida": (
        "🛒 ¡Perfecto! Vamos a armar tu pedido.\n"
        "Dime qué te gustaría ordenar y la cantidad."
    ),
    "estado_pedido": (
        "📦 Déjame revisar el estado de tu pedido…\n"
        "¿Me puedes dar tu nombre o número de orden?"
    ),
    "salud": (
        "💚 ¡Me encanta que te interese tu bienestar!\n"
        "¿Sobre qué tema te gustaría saber más: "
        "Sueño y descanso, alimentación, ejercicio, mente y espíritu?"
    ),
    "humano": (
        "👤 Entendido, te voy a conectar con una persona del equipo.\n"
        "Dame un momento por favor…"
    ),
    "saludo": (
        "¡Hola! 👋 Soy tu asistente de *HazloSano*.\n"
        "Puedo ayudarte con:\n"
        "🥗 Ver el menú\n"
        "🛒 Hacer un pedido\n"
        "📦 Estado de tu pedido\n"
        "💚 Tips de salud\n\n"
        "¿Qué te gustaría hacer?"
    ),
}

_DEFAULT_RESPONSE = (
    "¡Hola! 👋 Soy tu asistente de *HazloSano*.\n"
    "Puedo ayudarte con:\n"
    "🥗 Ver el menú\n"
    "🛒 Hacer un pedido\n"
    "📦 Estado de tu pedido\n"
    "💚 Tips de salud\n\n"
    "¿Qué te gustaría hacer?"
)