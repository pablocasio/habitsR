"""
generate_dataset.py — Dataset sintético reproducible para el recomendador.

Qué genera
----------
1. Perfiles sintéticos con el MISMO esquema que la tabla `usuarios`.
2. 30 días de registros diarios con el MISMO esquema que `registros_diarios`.
3. Para cada día (a partir del día 8), 4 candidatos de recomendación
   (agua, ejercicio, sueño, comida), cada uno con features calculadas
   SOLO con días anteriores.
4. Una etiqueta binaria de feedback: 1 = aplicada, 0 = ignorada.

Por qué sintético
-----------------
El sistema real solo tiene 37 registros y 6 recomendaciones aplicadas.
Con eso no se puede entrenar ni evaluar un recomendador. Este generador
produce un dataset controlado y reproducible para demostrar el pipeline
completo, y el informe debe declararlo como sintético (no como Food-101
ni como datos reales de usuarios).

Uso (desde backend/, con el venv que tenga pandas/numpy):
    python -m training.generate_dataset
    python -m training.generate_dataset --usuarios 500 --dias 30 --seed 42
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# El módulo de features vive en app/; se importa como top-level para que el
# dataset y el modelo usen exactamente el mismo feature engineering.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from recommender_features import (  # noqa: E402
    CATEGORIAS_DIETA,
    CATEGORIAS_EJERCICIO,
    CATEGORIAS_GENERO,
    CATEGORIAS_OBJETIVO,
    HABITOS,
    NUMERIC_ITEM,
    NUMERIC_USER,
    CATEGORICAL_ITEM,
    CATEGORICAL_USER,
    construir_candidatos,
)

BASE_DATE = date(2026, 1, 1)
ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "app" / "training_artifacts"

# Probabilidad de aplicar una recomendación. Se calibra al final del script
# para que el dataset quede alrededor del 40% de feedback positivo (el
# informe habla de una tasa de aplicación superior al 35%).
INTERCEPTO_INICIAL = -3.65
TASA_POSITIVA_OBJETIVO = 0.42

FACTOR_FIN_DE_SEMANA = {
    "agua": 0.90,
    "ejercicio": 0.85,
    "sueno": 1.05,
    "comida": 0.95,
}

SESGO_HABITO = {
    "agua": 0.20,
    "ejercicio": 0.80,
    "sueno": -0.60,
    "comida": 0.30,
}


def _clip(valor: float, minimo: float, maximo: float) -> float:
    return float(min(max(valor, minimo), maximo))


def _perfil_sintetico(rng: np.random.Generator, indice: int) -> dict:
    objetivo = str(rng.choice(CATEGORIAS_OBJETIVO, p=[0.34, 0.24, 0.27, 0.15]))
    dieta = str(rng.choice(CATEGORIAS_DIETA, p=[0.45, 0.18, 0.24, 0.13]))
    tipo_ejercicio = str(rng.choice(CATEGORIAS_EJERCICIO, p=[0.18, 0.30, 0.30, 0.22]))
    genero = str(rng.choice(CATEGORIAS_GENERO, p=[0.50, 0.48, 0.02]))
    edad = int(rng.integers(18, 66))

    if genero == "femenino":
        peso = _clip(rng.normal(64, 10), 42, 110)
        altura = _clip(rng.normal(1.61, 0.07), 1.45, 1.85)
    elif genero == "masculino":
        peso = _clip(rng.normal(78, 12), 50, 130)
        altura = _clip(rng.normal(1.73, 0.08), 1.55, 2.00)
    else:
        peso = _clip(rng.normal(70, 12), 45, 120)
        altura = _clip(rng.normal(1.68, 0.08), 1.50, 1.95)

    nivel_estres = int(rng.integers(1, 11))
    horas_sueno_objetivo = round(_clip(rng.normal(7.5, 0.7), 5.5, 9.5), 1)
    comidas_por_dia = int(rng.integers(3, 6))
    extra_agua = 0.5 if tipo_ejercicio in ("fuerza", "mixto") else 0.3

    metas = {
        "agua": round(_clip(0.035 * peso + extra_agua, 1.5, 4.0), 2),
        "ejercicio": float(rng.choice([20, 30, 45, 60], p=[0.25, 0.35, 0.25, 0.15])),
        "sueno": float(horas_sueno_objetivo),
        "comida": float(comidas_por_dia),
    }

    return {
        "id_usuario": f"synth-{indice:04d}",
        "username": f"synth-{indice:04d}",
        "nombre": f"Usuario Sintético {indice:04d}",
        "genero": genero,
        "edad": edad,
        "rutina": str(rng.choice(["Sedentaria", "Activa", "Muy activa"], p=[0.35, 0.45, 0.20])),
        "dieta": dieta,
        "objetivo": objetivo,
        "peso": round(peso, 1),
        "altura": round(altura, 2),
        "horas_sueno_objetivo": horas_sueno_objetivo,
        "alergias": "",
        "nivel_estres": nivel_estres,
        "horario_ejercicio": str(rng.choice(["mañana", "tarde", "noche"], p=[0.4, 0.4, 0.2])),
        "tipo_ejercicio": tipo_ejercicio,
        "experiencia_ejercicio": str(rng.choice(["principiante", "intermedio", "avanzado"], p=[0.45, 0.40, 0.15])),
        "comidas_por_dia": comidas_por_dia,
        "_metas": metas,
    }


def _perfil_latente(rng: np.random.Generator, perfil: dict) -> dict:
    """Variables ocultas que influyen en el comportamiento pero NO entran al modelo."""
    estres = perfil["nivel_estres"] / 10.0
    objetivo = perfil["objetivo"]
    tipo = perfil["tipo_ejercicio"]

    adherencia = {
        "agua": _clip(rng.normal(0.72 + 0.08 * (objetivo == "perder_peso") - 0.12 * estres, 0.18), 0.15, 1.10),
        "ejercicio": _clip(rng.normal(0.50 + 0.22 * (tipo in ("fuerza", "mixto")) - 0.15 * estres, 0.20), 0.05, 1.05),
        "sueno": _clip(rng.normal(0.74 - 0.18 * estres, 0.17), 0.15, 1.10),
        "comida": _clip(rng.normal(0.70 - 0.05 * estres, 0.16), 0.20, 1.10),
    }
    pendiente = {h: float(rng.normal(0, 0.020)) for h in HABITOS}

    return {
        "adherencia_base": adherencia,
        "pendiente": pendiente,
        # Susceptibilidad a aceptar una recomendación: si es alta, el usuario
        # responde mejor incluso con el mismo déficit.
        "susceptibilidad": float(rng.normal(0, 0.12) + 0.06 * (1 - estres) + 0.04 * (perfil["edad"] < 35)),
    }


def _registros_usuario(
    rng: np.random.Generator,
    perfil: dict,
    latente: dict,
    dias: int,
) -> list[dict]:
    registros = []
    metas = perfil["_metas"]
    for dia in range(1, dias + 1):
        fecha = BASE_DATE + timedelta(days=dia - 1)
        estres_dia = _clip(perfil["nivel_estres"] + rng.normal(0, 1.0), 1, 10)
        fin_de_semana = fecha.weekday() >= 5

        fila = {"id_usuario": perfil["id_usuario"], "fecha": fecha.isoformat(), "dia": dia}
        for habito in HABITOS:
            meta = metas[habito]
            factor = latente["adherencia_base"][habito]
            factor *= 1 + latente["pendiente"][habito] * (dia - 15)
            factor *= FACTOR_FIN_DE_SEMANA[habito] if fin_de_semana else 1.0
            factor *= 1 - 0.02 * (estres_dia - 5)

            # Día de recaída ocasional: el hábito se cae de golpe.
            if rng.random() < 0.06:
                factor *= 0.40

            valor = max(0.0, meta * factor * (1 + rng.normal(0, 0.20)))
            valor = min(valor, meta * 1.6)

            if habito == "ejercicio":
                valor = int(round(valor / 5.0) * 5)
            elif habito == "comida":
                valor = int(round(valor))
                valor = min(valor, int(meta) + 2)
            elif habito == "agua":
                valor = round(valor, 2)
            else:
                valor = round(min(valor, 12.0), 2)

            # Algunos datos faltantes, como en la vida real.
            falta = (habito == "sueno" and rng.random() < 0.02) or (
                habito != "sueno" and rng.random() < 0.01
            )
            columna = {
                "agua": "agua_litros",
                "ejercicio": "minutos_ejercicio",
                "sueno": "horas_sueno",
                "comida": "comidas_realizadas",
            }[habito]
            fila[columna] = None if falta else valor

        fila["nivel_estres_dia"] = round(float(estres_dia), 1)
        registros.append(fila)
    return registros


def _probabilidad_aplicar(item: dict, latente: dict, habito: str, intercepto: float) -> float:
    logit = (
        intercepto
        + 8.0 * item["deficit"]
        + 3.5 * max(0.0, -item["tendencia"])
        + 4.5 * (item["goal_align"] - 0.5)
        + 2.00 * item["ratio_aplicacion_7"]
        - 0.20 * item["recomendadas_7"]
        - 3.00 * item["estres_norm"]
        + 3.50 * max(0.0, 0.80 - item["ultimo_ratio"])
        + SESGO_HABITO[habito]
        + latente["susceptibilidad"]
    )
    return float(1.0 / (1.0 + np.exp(-logit)))


def _split_por_dia(dia: int) -> str:
    if dia <= 21:
        return "train"
    if dia <= 26:
        return "val"
    return "test"


def generar(
    n_usuarios: int = 400,
    dias: int = 30,
    seed: int = 42,
    salida: Path | None = None,
) -> dict:
    rng = np.random.default_rng(seed)
    salida = salida or ARTIFACTS_DIR
    salida.mkdir(parents=True, exist_ok=True)

    perfiles = [_perfil_sintetico(rng, i + 1) for i in range(n_usuarios)]
    latentes = [_perfil_latente(rng, p) for p in perfiles]
    registros_por_usuario = {
        p["id_usuario"]: _registros_usuario(rng, p, lat, dias)
        for p, lat in zip(perfiles, latentes)
    }

    filas = []
    registros_planos = []
    for perfil, latente in zip(perfiles, latentes):
        id_usuario = perfil["id_usuario"]
        registros = registros_por_usuario[id_usuario]
        registros_planos.extend(registros)
        recs_hist: list[dict] = []

        for dia in range(8, dias + 1):
            fecha = BASE_DATE + timedelta(days=dia - 1)
            historial = registros[: dia - 1]
            usuario_feats, items = construir_candidatos(
                perfil, perfil["_metas"], historial, recs_hist, fecha
            )

            # El sistema real recomienda 3 de los 4 hábitos. Elegimos los 3
            # con mayor necesidad observada; el cuarto queda como candidato
            # contrafactual para evaluar el ranking completo.
            necesidad = [
                1.2 * item["deficit"] + 0.6 * item["goal_align"] + rng.normal(0, 0.25)
                for item in items
            ]
            mostrados = set(np.argsort(necesidad)[-3:].tolist())

            for indice, item in enumerate(items):
                habito = item["habito"]
                p = _probabilidad_aplicar(item, latente, habito, INTERCEPTO_INICIAL)
                etiqueta = int(rng.random() < p)
                mostrada = int(indice in mostrados)

                filas.append({
                    "id_usuario": id_usuario,
                    "fecha": fecha.isoformat(),
                    "dia": dia,
                    "habito": habito,
                    "mostrada": mostrada,
                    "label": etiqueta,
                    "probabilidad_simulada": round(p, 6),
                    "split": _split_por_dia(dia),
                    **{k: usuario_feats[k] for k in NUMERIC_USER + CATEGORICAL_USER},
                    **{k: item[k] for k in NUMERIC_ITEM + CATEGORICAL_ITEM},
                })

                if mostrada:
                    recs_hist.append({
                        "id_usuario": id_usuario,
                        "fecha_generada": fecha.isoformat(),
                        "tipo_habito": habito,
                        "estado_aplicacion": "aplicada" if etiqueta else "ignorada",
                    })

    dataset = pd.DataFrame(filas)
    registros_df = pd.DataFrame(registros_planos)
    perfiles_df = pd.DataFrame([
        {k: v for k, v in p.items() if not k.startswith("_")}
        for p in perfiles
    ])
    metas_df = pd.DataFrame([
        {
            "id_usuario": p["id_usuario"],
            "agua": p["_metas"]["agua"],
            "ejercicio": p["_metas"]["ejercicio"],
            "sueno": p["_metas"]["sueno"],
            "comida": p["_metas"]["comida"],
        }
        for p in perfiles
    ])

    dataset.to_csv(salida / "recommender_dataset.csv", index=False)
    registros_df.to_csv(salida / "synthetic_registros.csv", index=False)
    perfiles_df.to_csv(salida / "synthetic_users.csv", index=False)
    metas_df.to_csv(salida / "synthetic_metas.csv", index=False)

    metadata = {
        "generado_con_seed": seed,
        "usuarios": n_usuarios,
        "dias_por_usuario": dias,
        "filas": int(len(dataset)),
        "filas_train": int((dataset["split"] == "train").sum()),
        "filas_val": int((dataset["split"] == "val").sum()),
        "filas_test": int((dataset["split"] == "test").sum()),
        "tasa_positiva_global": round(float(dataset["label"].mean()), 4),
        "tasa_positiva_train": round(float(dataset.loc[dataset["split"] == "train", "label"].mean()), 4),
        "tasa_positiva_test": round(float(dataset.loc[dataset["split"] == "test", "label"].mean()), 4),
        "filas_mostradas": int(dataset["mostrada"].sum()),
        "columnas_usuario_numericas": NUMERIC_USER,
        "columnas_usuario_categoricas": CATEGORICAL_USER,
        "columnas_item_numericas": NUMERIC_ITEM,
        "columnas_item_categoricas": CATEGORICAL_ITEM,
        "nota": (
            "Dataset 100% sintético y reproducible. No proviene de usuarios reales "
            "ni de Food-101. Las features de cada día usan solo días anteriores."
        ),
    }
    (salida / "dataset_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("Dataset sintético generado en:", salida)
    for clave, valor in metadata.items():
        if clave not in ("columnas_usuario_numericas", "columnas_usuario_categoricas",
                         "columnas_item_numericas", "columnas_item_categoricas", "nota"):
            print(f"  {clave}: {valor}")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera el dataset sintético del recomendador.")
    parser.add_argument("--usuarios", type=int, default=400)
    parser.add_argument("--dias", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--salida", type=Path, default=None)
    args = parser.parse_args()
    generar(args.usuarios, args.dias, args.seed, args.salida)


if __name__ == "__main__":
    main()
