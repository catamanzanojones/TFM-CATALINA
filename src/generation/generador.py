"""
Generación de la respuesta y comprobación automática de sus citas.

La comprobación detecta páginas citadas que no estaban en el contexto (citas
inventadas). NO garantiza que la afirmación sea correcta ni que esté en esa
página: eso se revisa a mano o con las métricas de evaluación.
"""

import re
from dataclasses import dataclass

from src.generation.prompt import INSTRUCCIONES, NO_LO_SE, construir_prompt
from src.llm_clients import generar_texto
from src.retrieval.expansion import Contexto

PARENTESIS_CON_PAGINA = re.compile(r"\([^()]*\bpágs?\.[^()]*\)")
PAGINA_O_RANGO = re.compile(r"(\d+)(?:\s*[-–—]\s*(\d+))?")


@dataclass
class Respuesta:
    texto: str
    fuentes: list[Contexto]                  # contextos que cubren alguna página citada
    paginas_citadas: list[tuple[int, int]]   # (inicio, fin) de cada cita, sin repetir
    citas_sin_respaldo: list[tuple[int, int]]   # citas que no están en ningún contexto
    sin_respuesta: bool                      # True si el modelo dice que no lo sabe


def extraer_citas(texto: str) -> list[tuple[int, int]]:
    """Páginas de las citas "(pág. X)" o "(págs. X–Y)", en orden y sin repetir."""
    citas = []
    for parentesis in PARENTESIS_CON_PAGINA.findall(texto):
        for inicio, fin in PAGINA_O_RANGO.findall(parentesis):
            cita = (int(inicio), int(fin or inicio))
            if cita not in citas:
                citas.append(cita)
    return citas


def cubre(c: Contexto, cita: tuple[int, int]) -> bool:
    """¿La cita cae entera dentro de las páginas del contexto?"""
    return c.pagina_inicio is not None and c.pagina_inicio <= cita[0] and cita[1] <= c.pagina_fin


def respuesta_rechazada() -> Respuesta:
    """Respuesta fija cuando el router rechaza la pregunta: no se llama al LLM."""
    return Respuesta(NO_LO_SE, [], [], [], sin_respuesta=True)


def generar(pregunta: str, contextos: list[Contexto]) -> Respuesta:
    texto = generar_texto(construir_prompt(pregunta, contextos), INSTRUCCIONES)
    citas = extraer_citas(texto)
    return Respuesta(
        texto=texto,
        fuentes=[c for c in contextos if any(cubre(c, cita) for cita in citas)],
        paginas_citadas=citas,
        citas_sin_respaldo=[cita for cita in citas if not any(cubre(c, cita) for c in contextos)],
        sin_respuesta=NO_LO_SE in texto,
    )
