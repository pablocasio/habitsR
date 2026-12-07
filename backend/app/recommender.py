"""
recommender.py — Inferencia del recomendador RF-DL-03 sobre datos reales.

Carga los artefactos de `app/training_artifacts/` (modelo two-tower + ranking
MLP y preprocesador), construye las features del usuario con los últimos 30
días de `registros_diarios` y el feedback de `recomendaciones`, y devuelve el
ranking de los 4 hábitos candidatos.

Si los artefactos o PyTorch no están disponibles, devuelve [] y el sistema
sigue funcionando con el flujo anterior (LLM + plantillas). Nunca rompe la app.
"""

from __future__ import annotations

import functools
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from database import get_connection, obtener_perfil_usuario
from recommender_features import Preprocesador, construir_candidatos
from tools import consultar_historial, consultar_metas_activas

ARTIFACTS_DIR = Path(__file__).resolve().parent / "training_artifacts"
MODEL_PATH = ARTIFACTS_DIR / "recommender_model.pt"
PREPROCESSOR_PATH = ARTIFACTS_DIR / "preprocessor.joblib"


@functools.lru_cache(maxsize=1)
def _cargar_artefactos():
    if not MODEL_PATH.exists() or not PREPROCESSOR_PATH.exists():
        return None

    try:
        import torch

        from recommender_model import TwoTowerRanker

        checkpoint = torch.load(MODEL_PATH, map_location="cpu", weights_only=False)
        config = checkpoint["config"]
        modelo = TwoTowerRanker(
            user_dim=config["user_dim"],
            item_dim=config["item_dim"],
            dropout=config.get("dropout", 0.2),
        )
        modelo.load_state_dict(checkpoint["state_dict"])
        modelo.eval()

        preprocesador = Preprocesador.load(PREPROCESSOR_PATH)
        return {"modelo": modelo, "preprocesador": preprocesador, "config": config, "torch": torch}
    except Exception:
        # Sin torch, sin artefactos compatibles o checkpoint corrupto:
        # el recomendador simplemente no se usa.
        return None


def modelo_disponible() -> bool:
    return _cargar_artefactos() is not None


def _recomendaciones_recientes(id_usuario: str, dias: int = 7) -> list[dict]:
    desde = (date.today() - timedelta(days=dias)).isoformat()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """SELECT tipo_habito, estado_aplicacion, fecha_generada
           FROM recomendaciones
           WHERE id_usuario = ? AND fecha_generada >= ?
           ORDER BY fecha_generada ASC""",
        (id_usuario, desde),
    )
    filas = [dict(r) for r in cur.fetchall()]
    conn.close()
    return filas


def rank_habits(id_usuario: str, fecha: date | None = None) -> list[dict]:
    """
    Devuelve los 4 hábitos ordenados por probabilidad estimada de aplicación:

        [{"habito": "agua", "probabilidad": 0.72, "deficit": 0.31, ...}, ...]

    El ranking es lo que usa recommendations.py para priorizar los hábitos
    que el LLM va a redactar. No genera texto por sí solo.
    """
    artefactos = _cargar_artefactos()
    if artefactos is None:
        return []

    perfil = obtener_perfil_usuario(id_usuario)
    if not perfil:
        return []

    fecha = fecha or date.today()
    historial = consultar_historial(id_usuario, dias=30).get("registros", [])
    metas = consultar_metas_activas(id_usuario).get("metas_activas", [])
    recs = _recomendaciones_recientes(id_usuario)

    usuario, items = construir_candidatos(perfil, metas, historial, recs, fecha)
    filas = [{**usuario, **item} for item in items]

    preprocesador = artefactos["preprocesador"]
    x_usuario, x_item = preprocesador.transform_rows(filas)

    torch = artefactos["torch"]
    modelo = artefactos["modelo"]
    with torch.no_grad():
        scores = torch.sigmoid(
            modelo(torch.from_numpy(x_usuario), torch.from_numpy(x_item))
        ).numpy()

    resultado = []
    for item, score in zip(items, scores):
        resultado.append({
            "habito": item["habito"],
            "probabilidad": round(float(score), 4),
            "deficit": round(float(item["deficit"]), 4),
            "tendencia": round(float(item["tendencia"]), 4),
            "goal_align": round(float(item["goal_align"]), 2),
            "recomendadas_7": int(item["recomendadas_7"]),
            "aplicadas_7": int(item["aplicadas_7"]),
        })

    resultado.sort(key=lambda r: r["probabilidad"], reverse=True)
    return resultado


def metricas_modelo() -> dict | None:
    """Devuelve metrics.json si existe, para mostrarlo en la demo."""
    import json

    ruta = ARTIFACTS_DIR / "metrics.json"
    if not ruta.exists():
        return None
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return None
