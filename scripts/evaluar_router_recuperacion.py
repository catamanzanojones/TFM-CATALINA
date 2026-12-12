"""
Métricas del router y de la recuperación sobre eval/dataset.json. No genera
respuestas ni usa un LLM como juez (el router puede usarlo si su método lo pide).

Recuperación (solo preguntas del dominio, sin pasar por el router, para medir
cada pieza por separado):
  - Cada pregunta necesita uno o más DATOS. En "fragmentos_correctos" hay una
    lista por dato, con los fragmentos que lo contienen (el libro repite reglas:
    vale cualquiera de ellos).
  - Puesto de un dato = el del primer fragmento válido en el ranking completo.
  - Puesto de la pregunta = el del ÚLTIMO dato encontrado. Así, una multi-hop
    solo acierta en el top-k si están todos. Con dos datos, el mejor puesto
    posible es 2: en multi-hop el top-1 siempre es 0 y el MRR, como mucho, 0,5.
  - MRR = media de 1/puesto.

Uso (desde la raíz del proyecto):
    python -m scripts.evaluar_router_recuperacion
    python -m scripts.evaluar_router_recuperacion --sin-router
"""

import json
import sys

from scripts.calibrar_router import metricas
from src import config
from src.retrieval.retriever import cargar_indice, recuperar
from src.routing.router import decidir

DATASET = config.RAIZ / "eval" / "dataset.json"
SALIDA = config.RAIZ / "eval" / "resultados_router_recuperacion.json"


def resumen(puestos: list[int]) -> dict:
    n = len(puestos)
    return {"preguntas": n,
            **{f"top_{k}": round(sum(p <= k for p in puestos) / n, 4) for k in (1, 3, 5)},
            "mrr": round(sum(1 / p for p in puestos) / n, 4)}


def main():
    con_router = "--sin-router" not in sys.argv
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    total = cargar_indice().indice.ntotal
    ids = {c.id for c in cargar_indice().chunks}
    detalle = []
    for p in dataset:
        ranking = recuperar(p["pregunta"], total)
        fila = {"id": p["id"], "tipo": p["tipo"], "coseno_top1": round(ranking[0].puntuacion, 4)}
        if p["tipo"] != "fuera_de_dominio":
            puesto = {r.chunk.id: r.posicion for r in ranking}
            assert all(f in ids for dato in p["fragmentos_correctos"] for f in dato), p["id"]
            fila["puestos_por_dato"] = [min(puesto[f] for f in dato)
                                        for dato in p["fragmentos_correctos"]]
            fila["puesto"] = max(fila["puestos_por_dato"])
            fila["top5"] = [r.chunk.id for r in ranking[:5]]
        if con_router:
            d = decidir(p["pregunta"], ranking[0].puntuacion)
            fila["router"] = {"dentro": d.dentro, "metodo": d.metodo, "motivo": d.motivo}
        detalle.append(fila)

    dominio = [f for f in detalle if "puesto" in f]
    grupos = {"total": dominio,
              **{t: [f for f in dominio if f["tipo"] == t] for t in ("directa", "multi_hop")}}
    pendientes = sum(p["estado"] != "validada" for p in dataset)
    resultados = {
        "preguntas_pendientes_de_validar": pendientes,
        "recuperacion": {g: resumen([f["puesto"] for f in filas]) for g, filas in grupos.items()},
        "router": None, "detalle": detalle,
    }
    if con_router:
        resultados["router"] = {"metodo": config.ROUTER_METODO, **metricas(
            [f["tipo"] != "fuera_de_dominio" for f in detalle],
            [f["router"]["dentro"] for f in detalle])}
    SALIDA.write_text(json.dumps(resultados, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8", newline="\n")

    for f in detalle:
        print(f["id"], f["coseno_top1"], f.get("puestos_por_dato", "-"), f.get("top5", ""),
              f.get("router", {}).get("motivo", ""))
    for g, m in resultados["recuperacion"].items():
        print(f"{g:10} {m}")
    print("router:", resultados["router"])
    if pendientes:
        print(f"PROVISIONAL: {pendientes} preguntas sin validar en el libro")


if __name__ == "__main__":
    main()
