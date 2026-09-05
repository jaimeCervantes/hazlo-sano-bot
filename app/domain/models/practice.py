import uuid

from pydantic import BaseModel


class Study(BaseModel):
    """Un estudio que sostiene una práctica.

    El DOI va sin el prefijo `https://doi.org/`: es el identificador, y la URL es una forma de
    resolverlo que se escribe una sola vez al citar.

    `title`, `journal` y `year` son opcionales porque Crossref no conoce todos los DOIs. Cuando
    faltan se cita el DOI a secas: se pierde el nombre, nunca el enlace.
    """

    doi: str
    title: str | None = None
    journal: str | None = None
    year: int | None = None

    @property
    def url(self) -> str:
        return f"https://doi.org/{self.doi}"


class Practice(BaseModel):
    """Una práctica de los cuatro pilares, lista para enviarse por chat.

    Lleva `cue` porque en un chat la pregunta suele ser un momento —«no puedo dormir»— y la
    respuesta útil es otro momento, no un tema. Y lleva `safety_note` porque aquí la práctica llega
    **sola**, sin el artículo que en el sitio le da contexto: la instrucción de sistema de este bot
    prohíbe afirmaciones médicas fuertes y diagnósticos, y esa regla sólo se puede cumplir si la
    advertencia viaja pegada al consejo.
    """

    id: uuid.UUID
    key: str
    pillar_key: str
    title: str
    summary: str
    cue: str | None = None
    minimum: str | None = None
    how_to: str | None = None
    safety_note: str | None = None
    studies: list[Study] = []
