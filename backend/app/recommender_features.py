"""
recommender_features.py — Feature engineering del recomendador (RF-DL-03).

Este módulo es la ÚNICA fuente de verdad para construir las features del
modelo de ranking. Lo usan:

  - training/generate_dataset.py  (dataset sintético reproducible)
  - training/train_recommender.py (entrenamiento y evaluación)
  - app/recommender.py            (inferencia sobre datos reales)

La regla importante: las features de un día SOLO pueden usar información
de días anteriores. La recomendación se genera al inicio del día, así que
no se puede mirar el registro del mismo día (sería fuga de datos).
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta

import joblib
import numpy as np
from sklearn.preprocessing import OneHotEncoder, StandardScaler

HABITOS = ["agua", "ejercicio", "sueno", "comida"]

COLUMNA_POR_HABITO = {
    "agua": "agua_litros",
    "ejercicio": "minutos_ejercicio",
    "sueno": "horas_sueno",
    "comida": "comidas_realizadas",
}

# Alineación entre el objetivo del usuario y cada hábito. El modelo aprende
# que una recomendación alineada con el objetivo tiene más probabilidad de
# ser aceptada; este valor también es una feature de entrada.
ALINEACION_OBJETIVO = {
    "perder_peso": {"agua": 1.0, "ejercicio": 1.0, "comida": 0.8, "sueno": 0.6},
    "ganar_musculo": {"agua": 0.7, "ejercicio": 1.0, "comida": 1.0, "sueno": 0.8},
    "mantener": {"agua": 0.7, "ejercicio": 0.7, "comida": 0.7, "sueno": 0.7},
    "mejorar_sueno": {"agua": 0.5, "ejercicio": 0.6, "comida": 0.5, "sueno": 1.0},
}

CATEGORIAS_OBJETIVO = list(ALINEACION_OBJETIVO.keys())
CATEGORIAS_DIETA = ["balanceada", "vegetariana", "alta_proteina", "baja_carbohidratos"]
CATEGORIAS_EJERCICIO = ["ninguno", "cardio", "fuerza", "mixto"]
CATEGORIAS_GENERO = ["femenino", "masculino", "otro"]

# Columnas numéricas que alimentan cada torre. Deben coincidir exactamente
# con las que usa el entrenamiento y con las que arma _features_usuario /
# _features_item. El orden lo fija el preprocesador guardado.
NUMERIC_USER = [
    "edad",
    "peso",
    "altura",
    "nivel_estres",
    "horas_sueno_objetivo",
    "comidas_por_dia",
    "meta_agua",
    "meta_ejercicio",
    "meta_sueno",
    "meta_comidas",
    "adherencia_global_7",
    "dias_con_registro_7",
]
CATEGORICAL_USER = ["genero", "objetivo", "dieta", "tipo_ejercicio"]

NUMERIC_ITEM = [
    "deficit",
    "tendencia",
    "adherencia_7",
    "ultimo_ratio",
    "recomendadas_7",
    "aplicadas_7",
    "ratio_aplicacion_7",
    "goal_align",
    "estres_norm",
    "fin_de_semana",
    "dias_sin_registro",
]
CATEGORICAL_ITEM = ["habito"]

# Tope de recomendaciones semanales que el modelo considera. El dataset
# sintético nunca supera 7; los seeds de la BD real acumulan cientos de
# recomendaciones en pocos días. Acotar evita que una cuenta sembrada quede
# totalmente fuera de distribución al inferir. No afecta al entrenamiento
# (sus valores ya están por debajo del tope).
MAX_RECS_SEMANA = 10.0


class Preprocesador:
    """One-hot para categóricas + estandarización para numéricas.

    Vive en este módulo (y no en el script de entrenamiento) para que el
    artefacto joblib se pueda cargar igual desde `training/` y desde `app/`.
    Se ajusta SOLO con train para no filtrar información de validación/test.
    """

    def __init__(self):
        self.user_encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
        self.item_encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
        self.user_scaler = StandardScaler()
        self.item_scaler = StandardScaler()

    def fit(self, df) -> "Preprocesador":
        self.user_encoder.fit(df[CATEGORICAL_USER].astype(str))
        self.item_encoder.fit(df[CATEGORICAL_ITEM].astype(str))
        self.user_scaler.fit(df[NUMERIC_USER].fillna(0.0).astype(float))
        self.item_scaler.fit(df[NUMERIC_ITEM].fillna(0.0).astype(float))
        return self

    def transform(self, df) -> tuple[np.ndarray, np.ndarray]:
        user_num = self.user_scaler.transform(df[NUMERIC_USER].fillna(0.0).astype(float))
        user_cat = self.user_encoder.transform(df[CATEGORICAL_USER].astype(str))
        item_num = self.item_scaler.transform(df[NUMERIC_ITEM].fillna(0.0).astype(float))
        item_cat = self.item_encoder.transform(df[CATEGORICAL_ITEM].astype(str))
        usuario = np.hstack([user_num, user_cat]).astype(np.float32)
        item = np.hstack([item_num, item_cat]).astype(np.float32)
        return usuario, item

    def transform_rows(self, filas: list[dict]) -> tuple[np.ndarray, np.ndarray]:
        """Igual que transform(), pero sin depender de pandas en runtime."""
        def matriz_numerica(columnas):
            datos = np.array(
                [[fila.get(columna, 0.0) for columna in columnas] for fila in filas],
                dtype=float,
            )
            return np.nan_to_num(datos, nan=0.0, posinf=0.0, neginf=0.0)

        def matriz_categorica(columnas):
            return np.array(
                [[str(fila.get(columna, "")) for columna in columnas] for fila in filas],
                dtype=object,
            )

        user_num = self.user_scaler.transform(matriz_numerica(NUMERIC_USER))
        user_cat = self.user_encoder.transform(matriz_categorica(CATEGORICAL_USER))
        item_num = self.item_scaler.transform(matriz_numerica(NUMERIC_ITEM))
        item_cat = self.item_encoder.transform(matriz_categorica(CATEGORICAL_ITEM))
        usuario = np.hstack([user_num, user_cat]).astype(np.float32)
        item = np.hstack([item_num, item_cat]).astype(np.float32)
        return usuario, item

    def save(self, ruta) -> None:
        joblib.dump(self, ruta)

    @staticmethod
    def load(ruta) -> "Preprocesador":
        return joblib.load(ruta)


# ──────────────────────────────────────────────────────────────
# Normalización de texto libre del perfil real
# ──────────────────────────────────────────────────────────────

def _sin_acentos(texto: str) -> str:
    reemplazos = str.maketrans("áéíóúüñ", "aeiouun")
    return texto.lower().strip().translate(reemplazos)


def normalizar_objetivo(valor: str | None) -> str:
    texto = _sin_acentos(valor or "")
    if any(p in texto for p in ("perder", "bajar", "adelgaz", "peso")):
        return "perder_peso"
    if any(p in texto for p in ("ganar", "muscul", "masa", "fuerza")):
        return "ganar_musculo"
    if any(p in texto for p in ("sueno", "dormir", "descans")):
        return "mejorar_sueno"
    return "mantener"


def normalizar_dieta(valor: str | None) -> str:
    texto = _sin_acentos(valor or "")
    if "vegetar" in texto or "vegan" in texto:
        return "vegetariana"
    if "prote" in texto or "keto" in texto or "carn" in texto:
        return "alta_proteina"
    if "baja" in texto or "carbohidrato" in texto or "low" in texto:
        return "baja_carbohidratos"
    return "balanceada"


def normalizar_ejercicio(valor: str | None) -> str:
    texto = _sin_acentos(valor or "")
    if "fuerza" in texto or "pesa" in texto or "gym" in texto:
        return "fuerza"
    if "cardio" in texto or "correr" in texto or "caminar" in texto:
        return "cardio"
    if "mixto" in texto or "crossfit" in texto or "combin" in texto:
        return "mixto"
    return "ninguno"


def normalizar_genero(valor: str | None) -> str:
    texto = _sin_acentos(valor or "")
    if "fem" in texto or "mujer" in texto:
        return "femenino"
    if "masc" in texto or "hombre" in texto:
        return "masculino"
    return "otro"


# ──────────────────────────────────────────────────────────────
# Utilidades numéricas
# ──────────────────────────────────────────────────────────────

def _a_fecha(valor) -> date | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def _valores(historial: list[dict], columna: str) -> list[float]:
    valores = []
    for fila in historial:
        valor = fila.get(columna)
        if valor is not None and not (isinstance(valor, float) and math.isnan(valor)):
            valores.append(float(valor))
    return valores


def _promedio(valores: list[float]) -> float | None:
    return sum(valores) / len(valores) if valores else None


def _tendencia(valores: list[float]) -> float:
    """Pendiente de una regresión lineal simple; 0 si hay menos de 2 puntos."""
    if len(valores) < 2:
        return 0.0
    x = np.arange(len(valores), dtype=float)
    y = np.asarray(valores, dtype=float)
    return float(np.polyfit(x, y, 1)[0])


def _ratio(valor: float | None, meta: float) -> float | None:
    if valor is None or meta <= 0:
        return None
    return valor / meta


def _altura_en_metros(valor) -> float:
    """La BD real guarda la altura en cm (168); el dataset sintético en metros
    (1.68). Se normaliza a metros para que train e inferencia coincidan."""
    try:
        altura = float(valor)
    except (TypeError, ValueError):
        return 1.70
    if altura <= 0:
        return 1.70
    return altura / 100.0 if altura > 3.0 else altura


def _metas_desde_perfil(perfil: dict) -> dict[str, float]:
    peso = float(perfil.get("peso") or 70)
    tipo = normalizar_ejercicio(perfil.get("tipo_ejercicio"))
    extra = 0.5 if tipo in ("fuerza", "mixto") else 0.3
    return {
        "agua": max(1.0, min(4.5, 0.035 * peso + extra)),
        "ejercicio": 30.0,
        "sueno": float(perfil.get("horas_sueno_objetivo") or 8.0),
        "comida": float(perfil.get("comidas_por_dia") or 3),
    }


def _alias_meta(tipo: str) -> str:
    """La BD usa 'comidas'; el modelo usa 'comida'."""
    tipo = _sin_acentos(str(tipo))
    return {"comidas": "comida", "sueno": "sueno"}.get(tipo, tipo)


def normalizar_metas(metas) -> dict[str, float]:
    """Acepta el formato de la BD (lista de dicts) o un dict directo."""
    if isinstance(metas, dict):
        return {_alias_meta(k): float(v) for k, v in metas.items() if v is not None}
    resultado = {}
    for meta in metas or []:
        tipo = meta.get("tipo_meta") or meta.get("tipo")
        valor = meta.get("valor_objetivo") or meta.get("valor")
        if tipo and valor is not None:
            resultado[_alias_meta(tipo)] = float(valor)
    return resultado


def _historial_hasta(historial: list[dict], fecha: date, dias: int) -> list[dict]:
    """Registros de los `dias` anteriores a `fecha` (sin incluir el día)."""
    desde = fecha - timedelta(days=dias)
    filas = []
    for fila in historial:
        f = _a_fecha(fila.get("fecha"))
        if f is not None and desde <= f < fecha:
            filas.append(fila)
    filas.sort(key=lambda r: _a_fecha(r["fecha"]))
    return filas


def _recomendaciones_hasta(recs: list[dict], fecha: date, dias: int = 7) -> list[dict]:
    desde = fecha - timedelta(days=dias)
    filas = []
    for rec in recs:
        f = _a_fecha(rec.get("fecha_generada") or rec.get("fecha"))
        if f is not None and desde <= f < fecha:
            filas.append(rec)
    return filas


# ──────────────────────────────────────────────────────────────
# Features
# ──────────────────────────────────────────────────────────────

def construir_features_usuario(
    perfil: dict,
    metas,
    historial: list[dict],
    fecha: date | None = None,
) -> dict:
    fecha = fecha or date.today()
    metas_dict = normalizar_metas(metas)
    defaults = _metas_desde_perfil(perfil)
    metas_dict = {**defaults, **metas_dict}

    previos = _historial_hasta(historial, fecha, dias=7)
    ratios = []
    for habito, columna in COLUMNA_POR_HABITO.items():
        meta = metas_dict.get(habito, defaults[habito])
        valores = _valores(previos, columna)
        promedio = _promedio(valores)
        ratio = _ratio(promedio, meta)
        if ratio is not None:
            ratios.append(min(max(ratio, 0.0), 2.0))

    return {
        "edad": float(perfil.get("edad") or 30),
        "peso": float(perfil.get("peso") or 70),
        "altura": _altura_en_metros(perfil.get("altura") or 1.70),
        "nivel_estres": float(perfil.get("nivel_estres") or 5),
        "horas_sueno_objetivo": float(perfil.get("horas_sueno_objetivo") or 8),
        "comidas_por_dia": float(perfil.get("comidas_por_dia") or 3),
        "meta_agua": float(metas_dict["agua"]),
        "meta_ejercicio": float(metas_dict["ejercicio"]),
        "meta_sueno": float(metas_dict["sueno"]),
        "meta_comidas": float(metas_dict["comida"]),
        "adherencia_global_7": float(sum(ratios) / len(ratios)) if ratios else 0.0,
        "dias_con_registro_7": float(len({_a_fecha(f.get("fecha")) for f in previos})),
        "genero": normalizar_genero(perfil.get("genero")),
        "objetivo": normalizar_objetivo(perfil.get("objetivo")),
        "dieta": normalizar_dieta(perfil.get("dieta")),
        "tipo_ejercicio": normalizar_ejercicio(perfil.get("tipo_ejercicio")),
    }


def construir_features_item(
    habito: str,
    perfil: dict,
    metas,
    historial: list[dict],
    recs: list[dict],
    fecha: date | None = None,
) -> dict:
    fecha = fecha or date.today()
    metas_dict = normalizar_metas(metas)
    defaults = _metas_desde_perfil(perfil)
    meta = float(metas_dict.get(habito, defaults[habito]))
    columna = COLUMNA_POR_HABITO[habito]

    previos_3 = _historial_hasta(historial, fecha, dias=3)
    previos_7 = _historial_hasta(historial, fecha, dias=7)
    valores_3 = _valores(previos_3, columna)
    valores_7 = _valores(previos_7, columna)
    promedio_3 = _promedio(valores_3)
    promedio_7 = _promedio(valores_7)
    ultimo = valores_7[-1] if valores_7 else None

    adherencia = _ratio(promedio_7, meta)
    deficit = 1.0 - _ratio(promedio_3, meta) if promedio_3 is not None else 1.0
    ultimo_ratio = _ratio(ultimo, meta) if ultimo is not None else 0.0
    tendencia = _tendencia(valores_7) / meta if meta > 0 else 0.0

    recs_previas = [r for r in _recomendaciones_hasta(recs, fecha, dias=7)
                    if (r.get("tipo_habito") or r.get("habito")) == habito]
    recomendadas = min(float(len(recs_previas)), MAX_RECS_SEMANA)
    aplicadas = min(
        float(sum(1 for r in recs_previas if r.get("estado_aplicacion") == "aplicada")),
        MAX_RECS_SEMANA,
    )

    ultima_fecha = max((_a_fecha(f.get("fecha")) for f in previos_7
                        if _a_fecha(f.get("fecha")) is not None), default=None)
    dias_sin_registro = (fecha - ultima_fecha).days if ultima_fecha else 7.0

    objetivo = normalizar_objetivo(perfil.get("objetivo"))
    alineacion = ALINEACION_OBJETIVO.get(objetivo, ALINEACION_OBJETIVO["mantener"])[habito]

    return {
        "deficit": float(min(max(deficit, -1.0), 2.0)),
        "tendencia": float(min(max(tendencia, -1.0), 1.0)),
        "adherencia_7": float(min(max(adherencia or 0.0, 0.0), 2.0)),
        "ultimo_ratio": float(min(max(ultimo_ratio, 0.0), 2.0)),
        "recomendadas_7": recomendadas,
        "aplicadas_7": aplicadas,
        "ratio_aplicacion_7": float(aplicadas / recomendadas) if recomendadas else 0.0,
        "goal_align": float(alineacion),
        "estres_norm": float(min(max(float(perfil.get("nivel_estres") or 5) / 10.0, 0.0), 1.0)),
        "fin_de_semana": 1.0 if fecha.weekday() >= 5 else 0.0,
        "dias_sin_registro": float(min(max(dias_sin_registro, 0), 7)),
        "habito": habito,
    }


def construir_candidatos(
    perfil: dict,
    metas,
    historial: list[dict],
    recs: list[dict] | None = None,
    fecha: date | None = None,
) -> tuple[dict, list[dict]]:
    """
    Devuelve (features_usuario, [features_item_agua, ...]).

    En inferencia, `historial` y `recs` son los datos reales del usuario.
    En entrenamiento, los genera training/generate_dataset.py con el mismo
    esquema, de modo que train e inferencia comparten exactamente el mismo
    feature engineering.
    """
    fecha = fecha or date.today()
    recs = recs or []
    usuario = construir_features_usuario(perfil, metas, historial, fecha)
    items = [
        construir_features_item(h, perfil, metas, historial, recs, fecha)
        for h in HABITOS
    ]
    return usuario, items
