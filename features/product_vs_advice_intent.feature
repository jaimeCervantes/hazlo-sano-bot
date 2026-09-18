Feature: Separar consejo de búsqueda de producto por intención

  Context:
  - Problem: El bot no distingue "quiero comprar/encontrar X" de "quiero consejo sobre X"; antepone
    consejo+estudio en dos mensajes aunque el usuario solo quiera un producto, y busca productos
    automáticamente aunque el usuario solo pidiera consejo.
  - Savings: Menos mensajes de ruido y respuesta más rápida para quien ya sabe qué comprar; consejo
    y estudio en un solo mensaje, sin productos impuestos, para quien pide guía.
  - Why: Continúa la composición de pilares: primero qué hacer (consejo), después qué comprar
    (catálogo), sin mezclar ambos en el mismo turno cuando la intención ya es clara.

  As a usuario de Hazlo Sano
  I want que el bot entienda si busco un producto o pido consejo
  So that reciba justo lo que pedí, sin mensajes de más ni de menos

  @slice-1
  Scenario: Un pedido explícito de producto recibe solo productos
    Given el bot resuelve la intención del mensaje como "Find product or service" con confianza mayor a 0.5
    And el catálogo tiene productos que coinciden con la búsqueda
    When el bot procesa el mensaje
    Then el bot envía las recomendaciones de producto
    And el bot no envía un mensaje de consejo previo
    And el bot no envía una práctica ni un estudio

  @slice-1
  Scenario: Un pedido explícito de producto sin coincidencias recibe el mensaje de "no encontrado"
    Given el bot resuelve la intención del mensaje como "Find product or service" con confianza mayor a 0.5
    And el catálogo no tiene productos que coincidan con la búsqueda
    When el bot procesa el mensaje
    Then el bot envía el mensaje de que no encontró productos
    And el bot no envía un mensaje de consejo previo

  @slice-1
  Scenario Outline: Un pedido de consejo dentro de un pilar recibe un solo mensaje con el consejo y el estudio
    Given el bot resuelve la intención del mensaje como "<pilar>" con confianza mayor a 0.5
    And existe una práctica con estudio para esa intención y consulta
    When el bot procesa el mensaje
    Then el bot envía un único mensaje que combina el consejo y el estudio de la práctica
    And ese mensaje termina preguntando si quiere ver productos o servicios cercanos
    And el bot no busca productos automáticamente

    Examples:
      | pilar                               |
      | Sleep and rest                      |
      | Natural and nutritious food         |
      | Conscious movement and exercise     |
      | Emotional and psychological health  |

  @slice-1
  Scenario: Un pedido de consejo sin práctica disponible degrada al consejo solo, con la misma pregunta de cierre
    Given el bot resuelve la intención del mensaje como "Sleep and rest" con confianza mayor a 0.5
    And no existe ninguna práctica bajo el umbral para esa consulta
    When el bot procesa el mensaje
    Then el bot envía un único mensaje con el consejo
    And ese mensaje termina preguntando si quiere ver productos o servicios cercanos
    And el bot no busca productos automáticamente

  @slice-2
  Scenario: Confirmar tras un consejo dispara la búsqueda de productos de ese pilar
    Given el bot acaba de responder con un consejo de un pilar y la pregunta de cierre sobre productos, sin haber buscado productos todavía
    When el usuario responde con un mensaje que el bot resuelve como "Confirmation"
    Then el bot busca productos usando el pilar y la consulta original de ese consejo
    And el bot envía las recomendaciones encontradas, o el mensaje de "no encontrado" si no hay coincidencias

  @slice-2
  Scenario: Confirmar sin una oferta de consejo pendiente y reciente no dispara ninguna búsqueda
    Given no existe una oferta de consejo reciente y sin productos ya buscados para este usuario
    When el usuario responde con un mensaje que el bot resuelve como "Confirmation"
    Then el bot responde con el mensaje del LLM como antes
    And el bot no busca productos

  @slice-3
  Scenario: Un pilar con "seeks_product" verdadero también recibe solo productos
    Given el bot resuelve la intención del mensaje como uno de los 4 pilares con confianza mayor a 0.5
    And el bot marca "seeks_product" como verdadero para ese mensaje
    And el catálogo tiene productos que coinciden con la búsqueda
    When el bot procesa el mensaje
    Then el bot envía las recomendaciones de producto
    And el bot no envía un mensaje de consejo previo

  @slice-3
  Scenario: El mensaje de consejo en Telegram incluye un botón de confirmación
    Given el bot resuelve la intención del mensaje como uno de los 4 pilares con confianza mayor a 0.5
    And el canal del mensaje es Telegram
    When el bot procesa el mensaje
    Then el bot envía el mensaje de consejo
    And el bot envía un botón "Sí, buscar" además de la pregunta de cierre

  @slice-3
  Scenario: El mensaje de consejo en WhatsApp no incluye botón, solo el texto
    Given el bot resuelve la intención del mensaje como uno de los 4 pilares con confianza mayor a 0.5
    And el canal del mensaje es WhatsApp
    When el bot procesa el mensaje
    Then el bot envía el mensaje de consejo
    And el bot no envía ningún botón

  @slice-3
  Scenario: Pulsar el botón de confirmación busca productos sin volver a llamar al LLM
    Given el bot acaba de responder con un consejo de un pilar y el botón de confirmación, sin haber buscado productos todavía
    When el usuario pulsa el botón "Sí, buscar"
    Then el bot busca productos usando el pilar y la consulta original de ese consejo
    And el bot no vuelve a resolver la intención con el LLM
