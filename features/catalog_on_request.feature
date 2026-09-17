Feature: Catálogo a petición

  Context:
  - Problem: tras el consejo y la práctica, el bot vuelca productos que nadie pidió, y cierra el
    primer mensaje con una pregunta de compromiso ("¿a qué hora vas a correr?") a la que no puede
    dar seguimiento porque no guarda nada.
  - Savings: deja de enviar hasta tres fichas de producto por sesión a quien no las quería, deja de
    prometer un seguimiento que no existe, y hace medible cuánta gente sí quiere el catálogo.
  - Why: primero qué hacer, después qué hay cerca para hacerlo, y solo si lo piden.

  As una persona que escribe al bot por uno de los cuatro pilares
  I want que me pregunten antes de mandarme productos
  So that la conversación termine en consejo y no en catálogo

  @slice-1
  Scenario: Con una consulta de pilar, el bot ofrece buscar en vez de mandar productos
    Given una persona escribe "no puedo dormir"
    And el bot reconoce la intención "Sleep and rest" con confianza 0.9
    When el bot atiende el mensaje
    Then el bot ofrece buscar productos y servicios relacionados
    And el bot no envía ningún producto

  @slice-1
  Scenario Outline: Aceptar la oferta dispara la búsqueda con la consulta original
    Given el bot ofreció buscar productos hace 5 minutos para la consulta "no puedo dormir"
    When la persona responde "<respuesta>"
    Then el bot busca productos para la consulta "no puedo dormir"
    And el bot envía los productos encontrados
    And la oferta queda marcada como aceptada

    Examples:
      | respuesta |
      | sí        |
      | dale      |
      | busca     |

  @slice-1
  Scenario: Ignorar la oferta no manda productos
    Given el bot ofreció buscar productos hace 5 minutos para la consulta "no puedo dormir"
    And el bot reconoce la intención "Natural and nutritious food" con confianza 0.9
    When la persona responde "¿y a qué hora conviene cenar?"
    Then el bot no envía ningún producto

  @slice-1
  Scenario: Una oferta de ayer no la revive un sí de hoy
    Given el bot ofreció buscar productos hace 3 horas para la consulta "no puedo dormir"
    When la persona responde "sí"
    Then el bot no envía ningún producto

  @slice-1
  Scenario: Quien pide un producto no tiene que pedirlo dos veces
    Given una persona escribe "¿dónde consigo miel cruda?"
    And el bot reconoce la intención "Find product or service" con confianza 0.9
    When el bot atiende el mensaje
    Then el bot envía los productos encontrados
    And el bot no ofrece buscar productos

  @slice-1b
  Scenario: Se busca con los términos concretos que propuso el modelo
    Given una persona escribe "no puedo dormir"
    And el bot reconoce la intención "Sleep and rest" con confianza 0.9
    And el modelo propone buscar "cortinas opacas, té relajante, antifaz para dormir"
    When el bot atiende el mensaje
    Then el bot ofrece buscar productos y servicios relacionados
    When la persona responde "sí"
    Then el bot busca productos para la consulta "cortinas opacas, té relajante, antifaz para dormir"
    And el bot no busca productos para la consulta "no puedo dormir"

  @slice-1b
  Scenario: Sin términos del modelo se busca con el mensaje, como siempre
    Given el bot ofreció buscar productos hace 5 minutos para la consulta "no puedo dormir"
    When la persona responde "sí"
    Then el bot busca productos para la consulta "no puedo dormir"

  @slice-1b
  Scenario: Quien pide un producto también se beneficia de los términos
    Given una persona escribe "¿dónde consigo miel cruda?"
    And el bot reconoce la intención "Find product or service" con confianza 0.9
    And el modelo propone buscar "miel cruda, miel de abeja local, apicultores"
    When el bot atiende el mensaje
    Then el bot busca productos para la consulta "miel cruda, miel de abeja local, apicultores"
    And el bot envía los productos encontrados

  @slice-2 @future
  Scenario: El bot ofrece prácticas del pilar para elegir una
    Given una persona escribe "no puedo dormir"
    When el bot atiende el mensaje
    Then el bot ofrece varias prácticas del pilar del sueño para elegir

  @slice-3 @future
  Scenario: Elegir una práctica la deja adoptada y recordable
    Given el bot ofreció varias prácticas del pilar del sueño
    When la persona elige una
    Then la práctica queda adoptada para esa persona con el canal de origen
    And el bot puede recordársela después
