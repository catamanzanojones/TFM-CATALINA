"""
Pipeline completo:
    pregunta -> recuperación -> router -> (expansión al padre) -> respuesta

La búsqueda va antes que el router porque este necesita el coseno del mejor
fragmento. Es barata (un embedding) y, si la pregunta se acepta, se reutiliza. Si
se rechaza, se devuelve la frase fija sin llamar al modelo de generación.

Uso desde la terminal (en la raíz del proyecto):
    python -m src.pipeline "¿Qué es un fallo total?"
    python -m src.pipeline "¿Qué es un fallo total?" -k 3 --sin-expansion
    python -m src.pipeline "¿Qué es un fallo total?" --sin-router
"""

import argparse
from dataclasses import dataclass

from src import config
from src.generation.generador import Respuesta, generar, respuesta_rechazada
from src.generation.prompt import cabecera, formato_paginas
from src.retrieval.expansion import Contexto, expandir, sin_expandir
from src.retrieval.retriever import Resultado, recuperar
from src.routing.router import Decision, decidir


@dataclass
class ResultadoPipeline:
    """Todo lo que ha pasado con una pregunta (hará falta en la evaluación)."""
    pregunta: str
    respuesta: Respuesta            # texto, fuentes usadas y comprobación de citas
    recuperados: list[Resultado]    # salida del retriever
    contextos: list[Contexto]       # lo que ha leído el LLM (vacío si se rechaza)
    decision: Decision | None       # qué decidió el router; None si está desactivado


def preguntar(pregunta: str, k: int = config.TOP_K,
              expandir_padre: bool = config.EXPANDIR_CONTEXTO,
              usar_router: bool = config.USAR_ROUTER) -> ResultadoPipeline:
    recuperados = recuperar(pregunta, k)
    decision = decidir(pregunta, recuperados[0].puntuacion) if usar_router else None
    if decision and not decision.dentro:
        return ResultadoPipeline(pregunta, respuesta_rechazada(), recuperados, [], decision)
    contextos = expandir(recuperados) if expandir_padre else sin_expandir(recuperados)
    return ResultadoPipeline(pregunta, generar(pregunta, contextos), recuperados, contextos, decision)


def mostrar(r: ResultadoPipeline) -> None:
    print(f"\nPREGUNTA: {r.pregunta}")
    if r.decision:
        print(f"ROUTER: {'DENTRO' if r.decision.dentro else 'FUERA'} de dominio ({r.decision.motivo})")
    else:
        print("ROUTER: desactivado")
    print(f"\n{r.respuesta.texto}\n\nFUENTES CITADAS:")
    for c in r.respuesta.fuentes:
        print(f"  - {cabecera(c)}")
    if not r.respuesta.fuentes:
        print("  (ninguna)")
    for cita in r.respuesta.citas_sin_respaldo:
        print(f"  AVISO: cita que no está en el contexto: {formato_paginas(*cita)}")
    print("\nFRAGMENTOS RECUPERADOS:")
    for x in r.recuperados:
        c = x.chunk
        print(f"  {x.posicion}. {x.puntuacion:.4f}  {formato_paginas(c.pagina_inicio, c.pagina_fin)}"
              f"  {' > '.join(c.ruta)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Preguntar al sistema RAG.")
    parser.add_argument("pregunta")
    parser.add_argument("-k", type=int, default=config.TOP_K, help="fragmentos que se recuperan")
    parser.add_argument("--sin-expansion", action="store_true",
                        help="entregar al LLM los fragmentos sin expandir a su sección padre")
    parser.add_argument("--sin-router", action="store_true",
                        help="no comprobar antes si la pregunta es del dominio")
    args = parser.parse_args()
    mostrar(preguntar(args.pregunta, args.k, config.EXPANDIR_CONTEXTO and not args.sin_expansion,
                      config.USAR_ROUTER and not args.sin_router))
