# ---------------------------------------------------------------------------
# Keywords (Same as before, adapted for Stub)
# ---------------------------------------------------------------------------
_INTENT_KEYWORDS: dict[str, list[str]] = {
    "Health": [
        "💚",
        "salud",
        "saludable",
        "sano",
        "nutricion",
        "calorias",
        "dieta",
        "alimentacion",
        "ejercicio",
        "actividad fisica",
        "dormir",
        "sueno",
        "descanso",
        "habito",
        "habitos",
        "consejo",
        "recomendacion",
        "tip",
        "tips",
        "mente",
        "espiritu",
        "bienestar",
        "vitaminas",
        "proteina",
    ],
    "Human": [
        "agente",
        "humano",
        "persona",
        "hablar con alguien",
        "asesor",
        "operador",
        "ayuda real",
        "no entiendes",
        "no me entiendes",
        "quiero hablar",
        "comunicarme",
    ],
    "Greeting": [
        "hola",
        "buenos dias",
        "buenas tardes",
        "buenas noches",
        "buenas",
        "hey",
        "que tal",
        "que onda",
        "como estas",
        "saludos",
        "buen dia",
    ],
}


_INTENT_RESPONSES: dict[str, str] = {
    "ver_menu": (
        "🥗 *Menú HazloSano*\n\nAquí tienes nuestras opciones. https://wa.me/c/5212781126948 ¿Qué se te antoja hoy?"
    ),
    "pedido_comida": ("🛒 ¡Perfecto! Vamos a armar tu pedido.\nDime qué te gustaría ordenar y la cantidad."),
    "estado_pedido": ("📦 Déjame revisar el estado de tu pedido…\n¿Me puedes dar tu nombre o número de orden?"),
    "salud": (
        "💚 ¡Me encanta que te interese tu bienestar!\n"
        "¿Sobre qué tema te gustaría saber más: "
        "Sueño y descanso, alimentación, ejercicio, mente y espíritu?"
    ),
    "humano": ("👤 Entendido, te voy a conectar con una persona del equipo.\nDame un momento por favor…"),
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
