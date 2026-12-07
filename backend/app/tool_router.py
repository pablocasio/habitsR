"""
tool_router.py — Inferencia del router de herramientas (RF-DL-02).

Carga `app/training_artifacts_agent/tool_router.joblib` y predice qué
herramienta de `tools.py` conviene para un mensaje del usuario.

Se usa como **prior blando** en agent.py: se le sugiere a Claude cuál es la
herramienta más probable, pero Claude sigue decidiendo. Si faltan los
artefactos, `predecir_tool()` devuelve None y el agente funciona igual.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

ARTIFACTS_DIR = Path(__file__).resolve().parent / "training_artifacts_agent"
MODEL_PATH = ARTIFACTS_DIR / "tool_router.joblib"

ETIQUETA_NINGUNA = "ninguna"


@functools.lru_cache(maxsize=1)
def _cargar_modelo():
    if not MODEL_PATH.exists():
        return None
    try:
        import joblib

        return joblib.load(MODEL_PATH)
    except Exception:
        return None


def router_disponible() -> bool:
    return _cargar_modelo() is not None


def predecir_tool(mensaje: str) -> dict | None:
    """
    Devuelve:
        {
          "tool": "consultar_historial",
          "confianza": 0.87,
          "top3": [{"tool": ..., "probabilidad": ...}, ...]
        }
    o None si el modelo no está disponible.

    `tool == "ninguna"` significa que no hace falta llamar una herramienta.
    """
    modelo = _cargar_modelo()
    if modelo is None or not mensaje or not mensaje.strip():
        return None

    probabilidades = modelo.predict_proba([mensaje])[0]
    clases = list(modelo.classes_)
    orden = sorted(zip(clases, probabilidades), key=lambda par: par[1], reverse=True)

    return {
        "tool": orden[0][0],
        "confianza": round(float(orden[0][1]), 4),
        "top3": [
            {"tool": clase, "probabilidad": round(float(prob), 4)}
            for clase, prob in orden[:3]
        ],
    }


def metricas_router() -> dict | None:
    ruta = ARTIFACTS_DIR / "metrics.json"
    if not ruta.exists():
        return None
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return None
