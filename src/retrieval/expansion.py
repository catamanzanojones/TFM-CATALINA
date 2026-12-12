"""
Expansión al padre: se BUSCA con fragmentos pequeños (su embedding es preciso)
pero al LLM se le ENTREGA la sección que los rodea (tiene las reglas completas).

Regla (decidida con los datos de E6): cada fragmento se sustituye por
su ancestro MÁS GRANDE que quepa en config.MAX_CONTEXTO_PADRE caracteres.
  - Si no cabe ningún ancestro, se prueba con su propia sección: recompone las
    que el chunker partió por ser largas.
  - Si tampoco cabe, se queda el fragmento original.
  - Si varios fragmentos llevan a la misma sección, se envía una sola vez, en el
    puesto del mejor de ellos.

Se aplica DESPUÉS de buscar: no cambia qué se recupera, solo qué lee el LLM. Por
eso se puede activar y desactivar para comparar (experimento P4).
"""

import json
from dataclasses import dataclass
from functools import lru_cache

from src import config
from src.retrieval.retriever import Resultado


@dataclass
class Contexto:
    """Un bloque de texto que se entrega al LLM, con los datos para citarlo."""
    documento: str
    ruta: list[str]
    pagina_inicio: int | None
    pagina_fin: int | None
    texto: str
    puntuacion: float          # la del mejor fragmento que lo ha traído
    chunks_ids: list[str]      # fragmentos recuperados que representa
    seccion_id: str | None = None   # sección entregada; None si es el fragmento tal cual


@lru_cache(maxsize=None)
def cargar_secciones(nombre: str = "estructural") -> dict:
    """Almacén {id de sección: datos} que guarda faiss_store.py."""
    ruta = config.CARPETA_STORAGE / f"secciones_{nombre}.json"
    return json.loads(ruta.read_text(encoding="utf-8"))


def seccion_completa(seccion_id: str, almacen: dict) -> tuple[str, list[int]]:
    """
    Texto de una sección con todas sus subsecciones, en orden de lectura, y las
    páginas que abarca. El almacén solo guarda el texto propio de cada una, así
    que se recorre el árbol hacia abajo (función recursiva).
    """
    s = almacen[seccion_id]
    textos = [s["texto"]] if s["texto"] else []
    paginas = [p for p in (s["pagina_inicio"], s["pagina_fin"]) if p is not None]
    for hijo_id in s["hijos_ids"]:
        texto_hijo, paginas_hijo = seccion_completa(hijo_id, almacen)
        if texto_hijo:
            textos.append(texto_hijo)
        paginas += paginas_hijo
    return "\n\n".join(textos), paginas


def sin_expandir(resultados: list[Resultado]) -> list[Contexto]:
    """Cada fragmento recuperado, tal cual."""
    return [Contexto(r.chunk.documento, r.chunk.ruta, r.chunk.pagina_inicio,
                     r.chunk.pagina_fin, r.chunk.texto, r.puntuacion, [r.chunk.id])
            for r in resultados]


def expandir(resultados: list[Resultado], maximo: int = config.MAX_CONTEXTO_PADRE) -> list[Contexto]:
    """Sustituye cada fragmento por su ancestro más grande que quepa en `maximo`."""
    almacen = cargar_secciones()
    contextos, por_seccion = [], {}
    for r, original in zip(resultados, sin_expandir(resultados)):
        # Candidatas de la más general (capítulo) a la más concreta (la propia).
        # ruta[i] es el título de candidatas[i].
        candidatas = r.chunk.ancestros_ids + ([r.chunk.seccion_id] if r.chunk.seccion_id else [])
        elegido = original
        for i, seccion_id in enumerate(candidatas):
            texto, paginas = seccion_completa(seccion_id, almacen)
            if len(texto) <= maximo:
                elegido = Contexto(r.chunk.documento, r.chunk.ruta[:i + 1], min(paginas),
                                   max(paginas), texto, r.puntuacion, [r.chunk.id], seccion_id)
                break   # la primera que cabe es la más grande
        repetido = por_seccion.get(elegido.seccion_id) if elegido.seccion_id else None
        if repetido:
            repetido.chunks_ids.append(r.chunk.id)   # ya está incluida
            continue
        if elegido.seccion_id:
            por_seccion[elegido.seccion_id] = elegido
        contextos.append(elegido)
    return contextos
