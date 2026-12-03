Feature: Telegram entiende fotos y álbumes como Messenger

  Context:
  - Problem: el parser de Telegram descarta todo mensaje sin texto. Una foto sola, una foto con "¿tienes este?" escrito junto a ella o un álbum no reciben respuesta.
  - Savings: no perder a quien pregunta con una foto, y no tener que contestarle a mano.
  - Why: que los canales del bot entiendan lo mismo; Messenger ya lee imágenes y álbumes.

  As a cliente que vio un producto
  I want mandar su foto por Telegram, sola o en un álbum
  So that el bot me diga si lo tienen en vez de ignorarme

  # ---------------------------------------------------------------------------------------------
  # Slice 1 — Lo que se escribe junto a una foto se contesta
  # ---------------------------------------------------------------------------------------------

  @slice-1
  Scenario: Una foto con texto se contesta por su texto
    Given una persona en Telegram
    When manda una foto con el texto "¿tienes pan de masa madre?"
    Then el bot atiende el mensaje "¿tienes pan de masa madre?"

  # Telegram pone el texto del álbum en una sola foto, así que la regla del escenario anterior basta.
  @slice-1
  Scenario: Un álbum con texto recibe una sola respuesta
    Given una persona en Telegram
    When manda un álbum de 3 fotos con el texto "¿tienen estos?" en la primera
    Then el bot atiende 1 mensaje

  # ---------------------------------------------------------------------------------------------
  # Slice 2 — La foto llega a Gemini, en el mismo molde que Messenger
  # ---------------------------------------------------------------------------------------------

  # Hasta el slice 2 una foto sin texto no se atendía: contestarla sin ver la imagen habría sido pedir el
  # nombre del producto una vez por cada foto de un álbum. Las de un álbum siguen así hasta el slice 3.
  @slice-2
  Scenario: Una foto sin texto llega al modelo
    Given una persona en Telegram
    When manda una foto sin texto
    Then el bot atiende 1 mensaje
    And el modelo recibe la imagen junto con el mensaje

  # El enlace de una foto de Telegram lleva el token del bot. Lo que se guarda y se registra es el
  # `file_id`, que sin el token no sirve de nada.
  @slice-2
  Scenario: El token del bot no queda guardado ni en los registros
    Given una persona en Telegram
    When manda una foto sin texto
    Then lo guardado del mensaje no contiene el token del bot
    And los registros no contienen el token del bot

  # ---------------------------------------------------------------------------------------------
  # Slice 3 — El álbum completo, una sola respuesta
  # ---------------------------------------------------------------------------------------------

  # Telegram manda cada foto del álbum en su propio aviso, casi al mismo tiempo. El bot espera unos
  # segundos a las demás y atiende el álbum una sola vez.
  @slice-3
  Scenario: Las fotos de un álbum llegan juntas al modelo
    Given una persona en Telegram
    When manda un álbum de 3 fotos sin texto
    Then el bot atiende 1 mensaje
    And el modelo recibe las 3 imágenes

  @slice-3
  Scenario: El texto del álbum cuenta aunque no venga en la primera foto
    Given una persona en Telegram
    When manda un álbum de 3 fotos con el texto "¿tienen estos?" en la segunda
    Then el bot atiende el mensaje "¿tienen estos?"
    And el modelo recibe las 3 imágenes
