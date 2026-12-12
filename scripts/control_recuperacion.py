"""
Punto de control de la recuperación: ¿se recupera el fragmento que contiene la respuesta?

Las preguntas y sus páginas se fijaron LEYENDO el libro, antes de ejecutar
ninguna búsqueda, para no favorecer al sistema. Un acierto exige que el
fragmento del top-k contenga la respuesta, no solo que coincida la página. En la
multi-hop tienen que aparecer todas las partes.

Uso (desde la raíz del proyecto):
    python -m scripts.control_recuperacion                (solo recuperación, sin generar)
    python -m scripts.control_recuperacion --respuestas   (prueba cualitativa: 12 respuestas,
                                                           con y sin expansión al padre)
"""

import json
import sys

from src import config
from src.pipeline import preguntar
from src.retrieval.retriever import cargar_indice, recuperar

# "esperados": una entrada por cada dato necesario: (página, id del chunk).
PREGUNTAS = [
    {"capitulo": "Reglas",
     "pregunta": "¿Cuánto daño agravado a la Salud puede curarse un vampiro cada noche?",
     "esperados": [(127, "e0035")]},
    {"capitulo": "Personajes",
     "pregunta": "¿Cuánta Fuerza de Voluntad recupera un personaje al empezar una sesión?",
     "esperados": [(158, "e0103")]},
    {"capitulo": "Disciplinas",
     "pregunta": "¿Puede un vampiro usar Dominación para obligar a alguien a contarle lo que sabe?",
     "esperados": [(255, "e0172")]},
    {"capitulo": "Sistemas avanzados",
     "pregunta": "¿Qué reserva de dados usa alguien que dispara una pistola en plena pelea cuerpo a cuerpo?",
     "esperados": [(302, "e0312")]},
    {"capitulo": "Multi-hop (Sistemas avanzados + Disciplinas)",
     "pregunta": "Si un vampiro ataca por sorpresa a otro con el poder Puño de Caín activo, "
                 "¿a qué dificultad hace el primer ataque y qué tipo de daño causa?",
     "esperados": [(300, "e0307"), (265, "e0214")]},
]

FUERA_DE_DOMINIO = "¿Quién ganó el Mundial de 2010?"


def prueba_cualitativa():
    """Respuestas con y sin expansión, guardadas en storage/ (citan el libro)."""
    salida = []
    for pregunta in [p["pregunta"] for p in PREGUNTAS] + [FUERA_DE_DOMINIO]:
        for expandir_padre in (False, True):
            # Sin router: E15 y E16 se midieron así.
            r = preguntar(pregunta, expandir_padre=expandir_padre, usar_router=False)
            fila = {
                "pregunta": pregunta, "expansion": expandir_padre,
                "respuesta": r.respuesta.texto,
                "citas": r.respuesta.paginas_citadas,
                "citas_sin_respaldo": r.respuesta.citas_sin_respaldo,
                "sin_respuesta": r.respuesta.sin_respuesta,
                "contextos": len(r.contextos),
                "caracteres": sum(len(c.texto) for c in r.contextos),
                "mejor_puntuacion": round(r.recuperados[0].puntuacion, 4),
            }
            salida.append(fila)
            print(json.dumps(fila, ensure_ascii=False, indent=1), flush=True)
            (config.CARPETA_STORAGE / "prueba_cualitativa.json").write_text(
                json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    total = cargar_indice().indice.ntotal
    aciertos = 0
    for n, p in enumerate(PREGUNTAS, 1):
        # Ranking completo: si algo no entra en el top-k, se ve en qué puesto quedó.
        ranking = {r.chunk.id: r for r in recuperar(p["pregunta"], total)}
        print(f"\n{n}. [{p['capitulo']}] {p['pregunta']}")
        correcto = True
        for pagina, chunk_id in p["esperados"]:
            r = ranking[chunk_id]
            dentro = r.posicion <= config.TOP_K
            correcto = correcto and dentro
            print(f"   esperado pág. {pagina} ({chunk_id}): puesto {r.posicion}, "
                  f"{r.puntuacion:.4f} -> {'SÍ' if dentro else 'NO RECUPERADO'}")
        aciertos += correcto
        for r in list(ranking.values())[:config.TOP_K]:
            c = r.chunk
            print(f"     {r.posicion}. {r.puntuacion:.4f} {c.id} págs. {c.pagina_inicio}-{c.pagina_fin} "
                  f"{' > '.join(c.ruta[-2:])}")
    print(f"\nAciertos: {aciertos} de {len(PREGUNTAS)} (mínimo para seguir: 3)")


if __name__ == "__main__":
    prueba_cualitativa() if "--respuestas" in sys.argv else main()
