"""
Construcción del prompt, a mano. Tiene dos partes:

  - INSTRUCCIONES (mensaje de sistema): reglas fijas, iguales en cada pregunta.
  - El mensaje del usuario: los contextos numerados, cada uno con su cabecera
    [documento, págs. X–Y, ruta], y al final la pregunta.

La pregunta va al final, después de un contexto largo, para que quede cerca de
donde el modelo empieza a responder.
"""

from src.retrieval.expansion import Contexto

# Frase fija: permite detectar automáticamente que el sistema no ha respondido.
NO_LO_SE = "No lo sé: el contexto recuperado no contiene la respuesta."

INSTRUCCIONES = f"""Eres un asistente que responde preguntas sobre un reglamento.

Reglas:
1. Responde SOLO con la información del contexto. No uses conocimiento propio, \
aunque creas saber la respuesta.
2. Cita la página de cada afirmación, justo detrás de ella, con el formato \
(pág. X) o (págs. X–Y). Usa las páginas de la cabecera del fragmento del que \
sale la afirmación.
3. El texto de los fragmentos remite a veces a otras páginas ("ver pág. N"). \
No cites esas páginas: no las has leído.
4. Si el contexto no contiene la respuesta, contesta exactamente: "{NO_LO_SE}"
5. Si el contexto solo responde a una parte, responde esa parte e indica qué falta.
6. Responde en español, de forma breve y directa."""


def formato_paginas(inicio: int | None, fin: int | None) -> str:
    if inicio is None:
        return "sin página"
    return f"pág. {inicio}" if inicio == fin else f"págs. {inicio}–{fin}"


def cabecera(c: Contexto) -> str:
    """[documento, págs. X–Y, ruta de títulos]"""
    partes = [c.documento, formato_paginas(c.pagina_inicio, c.pagina_fin)]
    if c.ruta:
        partes.append(" > ".join(c.ruta))
    return f"[{', '.join(partes)}]"


def construir_prompt(pregunta: str, contextos: list[Contexto]) -> str:
    """Mensaje del usuario: contexto numerado + pregunta."""
    bloques = [f"Fragmento {n} {cabecera(c)}\n{c.texto}" for n, c in enumerate(contextos, 1)]
    return "CONTEXTO\n\n" + "\n\n---\n\n".join(bloques) + f"\n\n---\n\nPREGUNTA\n{pregunta}"
