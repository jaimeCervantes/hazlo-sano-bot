# ---------------------------------------------------------------------------
# Keywords (Same as before, adapted for Stub)
# ---------------------------------------------------------------------------
_INTENT_KEYWORDS: dict[str, list[str]] = {
    "Find product or service": [
        "comprar",
        "precio",
        "menu",
        "catalogo",
        "productos",
        "pan",
        "crema",
        "pedido",
        "orden",
    ],
    "Sleep and rest": [
        "dormir",
        "sueno",
        "sueño",
        "descanso",
        "insomnio",
        "cansancio",
    ],
    "Natural and nutritious food": [
        "nutricion",
        "dieta",
        "alimentacion",
        "sano",
        "comer",
        "recetas",
        "calorias",
    ],
    "Conscious movement and exercise": [
        "ejercicio",
        "movimiento",
        "deporte",
        "entrenar",
        "actividad fisica",
        "rutina",
    ],
    "Emotional and psychological health": [
        "emocion",
        "emociones",
        "psicologia",
        "estres",
        "ansiedad",
        "mente",
        "espiritu",
        "meditar",
    ],
    "Health": [
        "salud",
        "saludable",
        "bienestar",
        "habitos",
        "sano",
        "💚",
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
    "Confirmation": [
        "si",
        "claro",
        "por supuesto",
        "de acuerdo",
        "ok",
        "vale",
        "asi es",
        "confirmar",
        "afirmativo",
    ],
    "Negation": [
        "no",
        "nunca",
        "jamas",
        "tampoco",
        "negativo",
        "cancelar",
    ],
}


_INTENT_RESPONSES: dict[str, str] = {
    "Find product or service": (
        "🥗 *Menú HazloSano*\n\nAquí tienes nuestras opciones. https://wa.me/c/5212781126948\n"
        "¿Qué te gustaría ordenar o sobre qué producto necesitas información?"
    ),
    "Sleep and rest": (
        "😴 ¡El descanso es fundamental!\n"
        "Te podemos compartir tips para mejorar tu sueño y recuperar tu energía.\n"
        "¿Qué aspecto de tu descanso te gustaría mejorar?"
    ),
    "Natural and nutritious food": (
        "🥑 La alimentación natural es clave para tu bienestar.\n"
        "Podemos ayudarte con recetas, información nutricional y hábitos alimenticios.\n"
        "¿Qué te gustaría aprender hoy sobre alimentación?"
    ),
    "Conscious movement and exercise": (
        "🏃‍♀️ ¡Moverse es vida!\n"
        "El ejercicio consciente aporta muchos beneficios físicos y mentales.\n"
        "¿Qué tipo de actividad física disfrutas o te gustaría empezar?"
    ),
    "Emotional and psychological health": (
        "🧘‍♀️ Tu salud emocional es tan importante como la física.\n"
        "Podemos compartirte técnicas para manejar el estrés, meditar o equilibrar tu mente.\n"
        "¿Cómo te sientes hoy?"
    ),
    "Health": (
        "💚 ¡Me encanta que te interese tu bienestar!\n"
        "¿Sobre qué tema te gustaría saber más: "
        "Sueño y descanso, alimentación, ejercicio, mente y espíritu?"
    ),
    "Greeting": (
        "¡Hola! 👋 Soy tu asistente de *HazloSano*.\n"
        "Puedo ayudarte con:\n"
        "🥗 Ver el menú y productos\n"
        "💚 Tips sobre nuestros 4 pilares de salud integral\n\n"
        "¿Qué te gustaría hacer hoy?"
    ),
    "Confirmation": (
        "✅ ¡Perfecto! Continuemos."
    ),
    "Negation": (
        "❌ Entendido. Si necesitas algo más, aquí estaré."
    ),
}

_DEFAULT_RESPONSE = (
    "¡Hola! 👋 Soy tu asistente de *HazloSano*.\n"
    "Puedo ayudarte con:\n"
    "🥗 Ver el menú y productos\n"
    "💚 Tips sobre nuestros 4 pilares de salud integral\n\n"
    "¿Qué te gustaría hacer hoy?"
)
