"""
Punto de control de la recuperación: ¿se recupera el fragmento que contiene la respuesta?

Las preguntas y sus páginas se fijaron LEYENDO el libro, antes de ejecutar
ninguna búsqueda, para no favorecer al sistema. Un acierto exige que el
fragmento del top-k contenga la respuesta, no solo que coincida la página. En la
multi-hop tienen que aparecer todas las partes.

Uso (desde la raíz del proyecto):
    python -m scripts.control_recuperacion
"""

from src import config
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
    main()
