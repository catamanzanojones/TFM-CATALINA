"""
Retriever: dada una pregunta, encuentra los k fragmentos más parecidos.

Pasos:
  1. La pregunta se convierte en un vector con el MISMO modelo que los chunks,
     pero con el prefijo de consulta ("task: search result | query: ...").
     Lo hace embeber_consulta(), que usa la caché: repetir una pregunta no
     gasta cuota.
  2. El índice normaliza ese vector y calcula su coseno con todos los chunks
     (búsqueda exacta). Lo hace IndiceVectorial.buscar().

No hay umbral mínimo de similitud: siempre devuelve k fragmentos, aunque
ninguno sea relevante (ver E9: hasta un texto sin relación tiene un coseno
alto). Decidir si la pregunta es del dominio es tarea del router (pendiente).
"""

from dataclasses import dataclass
from functools import lru_cache

from src import config
from src.chunking.chunker import Chunk
from src.embeddings.embedder import embeber_consulta
from src.vectorstore.faiss_store import IndiceVectorial


@dataclass
class Resultado:
    """Un fragmento recuperado, con su puesto y su similitud coseno."""
    posicion: int        # 1 = el más parecido
    puntuacion: float
    chunk: Chunk


@lru_cache(maxsize=None)
def cargar_indice(nombre: str = "estructural") -> IndiceVectorial:
    """Lee el índice de disco una sola vez por ejecución."""
    return IndiceVectorial.cargar(nombre)


def recuperar(pregunta: str, k: int = config.TOP_K) -> list[Resultado]:
    """Los k fragmentos más similares a la pregunta, de mayor a menor."""
    encontrados = cargar_indice().buscar(embeber_consulta(pregunta), k)
    return [Resultado(i, puntuacion, chunk)
            for i, (chunk, puntuacion) in enumerate(encontrados, 1)]
