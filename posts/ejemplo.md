---
# El id es la clave de idempotencia: volver a ejecutar el mismo archivo no republica.
id: 2026-08-01-sueno-profundo

# Variantes del mismo contenido. Un solo archivo no sirve para todas las redes:
# Reels, Shorts y TikTok piden 9:16; YouTube principal, 16:9.
# Las rutas se resuelven contra la carpeta de este archivo.
media:
  image: ./media/sueno.jpg
  # vertical: ./media/sueno-9x16.mp4
  # horizontal: ./media/sueno-16x9.mp4

targets:
  - facebook_page
  - instagram
  - threads
  - telegram
  - whatsapp
  - facebook_personal   # comparte la publicación de la Página; requiere un click tuyo

overrides:
  instagram:
    body: |
      El sueño profundo es cuando el cuerpo repara de verdad.

      #sueño #descanso #saludnatural #hazlosano

  whatsapp:
    # La Cloud API no admite texto libre hacia clientes: va plantilla aprobada.
    template: aviso_nuevo_contenido
    params: ["Sueño profundo"]
---
Dormir bien no es un lujo: es la base de todo lo demás.

Esta semana hablamos de las funciones del buen sueño y de por qué el descanso
profundo es el que repara.
