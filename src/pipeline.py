"""
Pipeline completo: pregunta -> recuperación -> (expansión al padre) -> respuesta.

Uso desde la terminal (en la raíz del proyecto):
    python -m src.pipeline "¿Qué es un fallo total?"
    python -m src.pipeline "¿Qué es un fallo total?" -k 3 --sin-expansion
"""

import argparse
from dataclasses import dataclass

from src import config
from src.generation.generador import Respuesta, generar
from src.generation.prompt import cabecera, formato_paginas
from src.retrieval.expansion import Contexto, expandir, sin_expandir
from src.retrieval.retriever import Resultado, recuperar


@dataclass
class ResultadoPipeline:
    """Todo lo que ha pasado con una pregunta (hará falta en la evaluación)."""
    pregunta: str
    respuesta: Respuesta            # texto, fuentes usadas y comprobación de citas
    recuperados: list[Resultado]    # salida del retriever
    contextos: list[Contexto]       # lo que ha leído el LLM


def preguntar(pregunta: str, k: int = config.TOP_K,
              expandir_padre: bool = config.EXPANDIR_CONTEXTO) -> ResultadoPipeline:
    recuperados = recuperar(pregunta, k)
    contextos = expandir(recuperados) if expandir_padre else sin_expandir(recuperados)
    return ResultadoPipeline(pregunta, generar(pregunta, contextos), recuperados, contextos)


def mostrar(r: ResultadoPipeline) -> None:
    print(f"\nPREGUNTA: {r.pregunta}\n\n{r.respuesta.texto}\n\nFUENTES CITADAS:")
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
    args = parser.parse_args()
    mostrar(preguntar(args.pregunta, args.k, config.EXPANDIR_CONTEXTO and not args.sin_expansion))
