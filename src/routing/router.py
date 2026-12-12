"""
Router: decide si una pregunta se puede responder con el corpus ANTES de gastar
una llamada de generación. "Dentro" significa respondible con las páginas
indexadas: una pregunta del mismo juego sobre un capítulo no indexado es "fuera".

Tres métodos:
  - "umbral":  compara el coseno del mejor fragmento recuperado con un umbral.
               No hace llamadas al LLM, pero solo mide si el TEMA se parece, no si
               la respuesta está.
  - "llm":     un LLM lee la pregunta y los títulos del libro (disponibles y no
               disponibles) y contesta DENTRO o FUERA.
  - "hibrido": el umbral decide los casos claros y el LLM solo la zona gris.

Los dos errores no cuestan lo mismo: rechazar una pregunta válida no tiene
arreglo, mientras que aceptar una mala todavía la puede frenar el prompt de
generación. Por eso, ante una salida inesperada del LLM, la pregunta se acepta.
"""

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache

from src import config
from src.llm_clients import generar_texto
from src.retrieval.expansion import cargar_secciones

INSTRUCCIONES_ROUTER = """Eres el filtro de entrada de un sistema que responde \
preguntas sobre un reglamento. El sistema SOLO puede leer una parte del libro.

Recibirás los títulos de los apartados disponibles, los de los no disponibles y \
una pregunta. Decide si la pregunta se puede responder con los disponibles.

- DENTRO: la respuesta estará, probablemente, en alguno de los apartados \
disponibles. La pregunta puede ser muy corta, coloquial o tener faltas.
- FUERA: trata de otro juego, otra edición, cultura general o un tema ajeno; o \
es de este reglamento, pero su respuesta está en los apartados no disponibles.

Contesta con una sola palabra: DENTRO o FUERA."""


@dataclass
class Decision:
    dentro: bool
    metodo: str      # cómo se ha decidido: "umbral" o "llm"
    coseno: float    # similitud del mejor fragmento recuperado
    motivo: str


@lru_cache(maxsize=1)
def titulos_del_libro() -> str:
    """
    Títulos disponibles (todos) y no disponibles (los tres niveles superiores),
    sacados del almacén de secciones. No hay nada del juego escrito a mano: con
    otro reglamento, las listas se generan solas.
    """
    almacen = cargar_secciones()

    def disponible(seccion_id):
        s = almacen[seccion_id]
        return bool(s["texto"]) or any(disponible(h) for h in s["hijos_ids"])

    si, no = [], []
    for seccion_id, s in almacen.items():
        if s["nivel"] == 0:
            continue
        sangria = "  " * (s["nivel"] - 1)
        if disponible(seccion_id):
            si.append(f"{sangria}- {s['titulo']}")
        elif s["nivel"] <= 3:
            no.append(f"{sangria}- {s['titulo']}")
    return ("APARTADOS DISPONIBLES\n" + "\n".join(si)
            + "\n\nAPARTADOS NO DISPONIBLES\n" + "\n".join(no))


def preguntar_al_llm(pregunta: str) -> str:
    """Salida literal del LLM, con caché en disco para no repetir llamadas."""
    mensaje = f"{titulos_del_libro()}\n\nPREGUNTA\n{pregunta}"
    clave = hashlib.sha256(
        f"{config.MODELO_LLM}|{INSTRUCCIONES_ROUTER}|{mensaje}".encode("utf-8")).hexdigest()
    ruta = config.CACHE_ROUTER
    cache = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    if clave not in cache:
        cache[clave] = generar_texto(mensaje, INSTRUCCIONES_ROUTER, razonamiento="low")
        ruta.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return cache[clave]


def num(x: float) -> str:
    return f"{x:.3f}".replace(".", ",")


def decidir_umbral(coseno: float, umbral: float = config.ROUTER_UMBRAL) -> Decision:
    dentro = coseno >= umbral
    return Decision(dentro, "umbral", coseno,
                    f"coseno {num(coseno)} {'≥' if dentro else '<'} umbral {num(umbral)}")


def decidir_llm(pregunta: str, coseno: float) -> Decision:
    salida = preguntar_al_llm(pregunta).strip().strip(".").upper()
    if salida not in ("DENTRO", "FUERA"):
        return Decision(True, "llm", coseno, f"salida inesperada del LLM ({salida[:40]!r}): se acepta")
    return Decision(salida == "DENTRO", "llm", coseno, f"el LLM la clasifica como {salida}")


def decidir_hibrido(pregunta: str, coseno: float, bajo: float = config.ROUTER_UMBRAL_BAJO,
                    alto: float = config.ROUTER_UMBRAL_ALTO) -> Decision:
    if coseno < bajo:
        return decidir_umbral(coseno, bajo)
    if coseno >= alto:
        return decidir_umbral(coseno, alto)
    decision = decidir_llm(pregunta, coseno)
    decision.motivo = (f"coseno {num(coseno)} en la zona gris [{num(bajo)}, {num(alto)}); "
                       + decision.motivo)
    return decision


def decidir(pregunta: str, coseno: float, metodo: str = config.ROUTER_METODO) -> Decision:
    """coseno: puntuación del mejor fragmento, que ya ha calculado el retriever."""
    if metodo == "umbral":
        return decidir_umbral(coseno)
    if metodo == "llm":
        return decidir_llm(pregunta, coseno)
    if metodo == "hibrido":
        return decidir_hibrido(pregunta, coseno)
    raise ValueError(f"Método de router desconocido: {metodo}")
