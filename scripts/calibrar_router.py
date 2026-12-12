"""
Calibración del router con eval/calibracion_router.json, un conjunto DISTINTO del
dataset de evaluación.

  1. Distribución del coseno del mejor fragmento, dentro y fuera de dominio.
  2. Umbral: se prueban los puntos medios entre cosenos consecutivos y se elige
     el de mayor exactitud equilibrada (a igualdad, el que menos válidas rechaza).
  3. Comparación de los tres métodos. Para el umbral y el híbrido se calcula
     también el resultado dejando una pregunta fuera cada vez (leave-one-out):
     se ajusta con las demás y se prueba con ella, para no evaluarse a sí mismos.

Uso (desde la raíz del proyecto):
    python -m scripts.calibrar_router             (compara los tres métodos)
    python -m scripts.calibrar_router --sin-llm   (solo cosenos y umbral, sin cuota)
"""

import json
import statistics
import sys

from src import config
from src.retrieval.retriever import recuperar
from src.routing.router import decidir_hibrido, decidir_llm, decidir_umbral

RUTA = config.RAIZ / "eval" / "calibracion_router.json"


def metricas(reales: list[bool], predichas: list[bool]) -> dict:
    """Matriz de confusión y medidas. "Positivo" = dentro de dominio."""
    pares = list(zip(reales, predichas))
    vp, fn = pares.count((True, True)), pares.count((True, False))
    vn, fp = pares.count((False, False)), pares.count((False, True))
    return {
        "dentro_aceptadas": vp, "dentro_rechazadas": fn,
        "fuera_rechazadas": vn, "fuera_aceptadas": fp,
        "exactitud": round((vp + vn) / len(pares), 4),
        # Media del acierto en cada clase: no depende de cuántas haya de cada una.
        "exactitud_equilibrada": round((vp / (vp + fn) + vn / (vn + fp)) / 2, 4),
    }


def ajustar_umbral(cosenos: list[float], reales: list[bool]) -> float:
    orden = sorted(set(cosenos))
    candidatos = [(a + b) / 2 for a, b in zip(orden, orden[1:])]

    def calidad(u):
        m = metricas(reales, [c >= u for c in cosenos])
        return m["exactitud_equilibrada"], -m["dentro_rechazadas"]
    return max(candidatos, key=calidad)


def ajustar_zona_gris(cosenos: list[float], reales: list[bool]) -> tuple[float, float]:
    """
    bajo: por debajo no hay ninguna pregunta de dentro -> se rechaza sin LLM.
    alto: por encima no hay ninguna de fuera -> se acepta sin LLM.
    Cada límite es el punto medio entre los dos cosenos que separa.
    """
    dentro = sorted(c for c, r in zip(cosenos, reales) if r)
    fuera = sorted(c for c, r in zip(cosenos, reales) if not r)
    previas = [c for c in fuera if c < dentro[0]]
    siguientes = [c for c in dentro if c > fuera[-1]]
    bajo = (previas[-1] + dentro[0]) / 2 if previas else 0.0
    alto = (fuera[-1] + siguientes[0]) / 2 if siguientes else 1.01
    return bajo, max(bajo, alto)


def main():
    con_llm = "--sin-llm" not in sys.argv
    preguntas = json.loads(RUTA.read_text(encoding="utf-8"))
    for p in preguntas:
        p["coseno"] = recuperar(p["pregunta"], 1)[0].puntuacion
        if con_llm:
            p["llm"] = decidir_llm(p["pregunta"], p["coseno"])
    cosenos, reales = [p["coseno"] for p in preguntas], [p["dentro"] for p in preguntas]

    print("\nCOSENO DEL MEJOR FRAGMENTO")
    tipos = list(dict.fromkeys((p["dentro"], p["tipo"]) for p in preguntas))
    for dentro, tipo in tipos:
        v = [p["coseno"] for p in preguntas if p["tipo"] == tipo]
        print(f"  {'DENTRO' if dentro else 'FUERA '} {tipo:22} n={len(v)} "
              f"mín {min(v):.3f} | mediana {statistics.median(v):.3f} | máx {max(v):.3f}")
    print("\nDETALLE, de mayor a menor coseno")
    for p in sorted(preguntas, key=lambda x: -x["coseno"]):
        fallo = "  <- FALLA EL LLM" if con_llm and p["llm"].dentro != p["dentro"] else ""
        print(f"  {p['coseno']:.4f} {'DENTRO' if p['dentro'] else 'fuera '} {p['id']} "
              f"{p['tipo']:21} {p['pregunta'][:70]}{fallo}")

    umbral = ajustar_umbral(cosenos, reales)
    bajo, alto = ajustar_zona_gris(cosenos, reales)
    print(f"\nUmbral: {umbral:.4f} | zona gris: [{bajo:.4f}, {alto:.4f})")

    loo_umbral, loo_hibrido, umbrales = [], [], []
    for i, p in enumerate(preguntas):
        c, r = cosenos[:i] + cosenos[i + 1:], reales[:i] + reales[i + 1:]
        umbrales.append(ajustar_umbral(c, r))
        loo_umbral.append(p["coseno"] >= umbrales[-1])
        if con_llm:
            zona = ajustar_zona_gris(c, r)
            loo_hibrido.append(decidir_hibrido(p["pregunta"], p["coseno"], *zona).dentro)
    print(f"Umbral al quitar una pregunta: entre {min(umbrales):.4f} y {max(umbrales):.4f}")

    resultados = {
        "umbral": ([decidir_umbral(c, umbral).dentro for c in cosenos], 0),
        "umbral (leave-one-out)": (loo_umbral, 0),
    }
    if con_llm:
        hibrido = [decidir_hibrido(p["pregunta"], p["coseno"], bajo, alto) for p in preguntas]
        resultados["llm"] = ([p["llm"].dentro for p in preguntas], len(preguntas))
        resultados["hibrido"] = ([d.dentro for d in hibrido],
                                 sum(d.metodo == "llm" for d in hibrido))
        resultados["hibrido (leave-one-out)"] = (loo_hibrido, None)
        raras = [p["id"] for p in preguntas if "inesperada" in p["llm"].motivo]
        print(f"Salidas inesperadas del LLM: {raras}")
    print("\nCOMPARACIÓN")
    for nombre, (pred, llamadas) in resultados.items():
        print(f"  {nombre:24} {metricas(reales, pred)} llamadas LLM: {llamadas}")


if __name__ == "__main__":
    main()
