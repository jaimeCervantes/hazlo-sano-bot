Feature: Messenger entiende imágenes y preguntas sin producto

  Context:
  - Problem: quien llega desde una publicación pregunta por un producto y el bot le contesta con otros o le dice que no hay.
  - Savings: ventas que se pierden en el primer mensaje y conversaciones que hay que atender a mano.
  - Why: Messenger es por donde llega la gente desde las publicaciones de las tiendas.

  As a cliente que vio una publicación
  I want que el bot entienda la imagen o el producto del que hablo
  So that me diga si lo tiene en vez de mandarme otra cosa

  @slice-1
  Scenario: Un aviso de Facebook con varios mensajes los entrega todos
    Given un aviso de Messenger con una imagen y el texto "Hola buen día, disculpa tiene disponible?"
    When llega al webhook de Facebook
    Then el bot recibe 2 mensajes en el mismo orden
    And el primero trae la imagen y no trae texto

  @slice-1
  Scenario: La imagen llega al modelo
    Given una persona en Messenger
    When manda solo una imagen de una publicación
    Then el modelo recibe la imagen junto con el mensaje

  @slice-1
  Scenario: Preguntar por disponibilidad sin decir qué producto
    Given una persona en Messenger
    And el modelo no sabe qué producto pide y propone preguntar "¿Qué producto buscas?"
    When escribe "Hola buen día, disculpa tiene disponible?"
    Then el bot contesta "¿Qué producto buscas?"
    And no envía productos

  @slice-2
  Scenario: Sin Gemini, la búsqueda sigue encontrando por palabras
    Given el catálogo tiene "Pan de Masa Madre Natural" y "Green Cleans — Sobre individual"
    And el servicio de embeddings no está disponible
    When se busca "Holaaa, vi tu publicación sobre pan de masa madre"
    Then el bot recomienda "Pan de Masa Madre Natural"
    And no recomienda "Green Cleans — Sobre individual"
