"""
train_agent_router.py — Entrena el router de herramientas del agente (RF-DL-02).

Qué hace
--------
Clasifica un mensaje del usuario en la herramienta que el agente debería usar:

    consultar_historial | consultar_metas_activas | guardar_meta |
    analizar_patron_cumplimiento | ninguna

Modelo: TF-IDF (palabras + n-gramas de caracteres) + regresión logística
multinomial. Es liviano, corre en CPU en segundos y da probabilidades
calibradas para mostrar confianza y Top-3.

Por qué esto y no LoRA
----------------------
El informe original prometía "Transformer + LoRA". Con 4 GB de VRAM, 2 GB de
RAM libre y torch CPU, afinar un LLM pequeño no es más rápido ni defendible
que un clasificador de intención entrenado sobre los schemas reales de tools.py.
Este script entrena ese clasificador y reporta métricas reales.

Salidas en app/training_artifacts_agent/:
    tool_router.joblib     → pipeline vectorizador + clasificador
    metrics.json           → métricas de val/test y baselines
    model_card.json        → ficha honesta del modelo
    training_log.csv       → barrido de C con accuracy/F1 en validación
    test_predictions.csv   → predicciones del test (plantillas no vistas)
    plots/*.png            → matriz de confusión y F1 por clase

Uso (desde backend/):
    python -m training.generate_agent_dataset --seed 42
    python -m training.train_agent_router --seed 42
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.pipeline import FeatureUnion, Pipeline

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "app" / "training_artifacts_agent"


def _cargar_dataset(ruta: Path) -> pd.DataFrame:
    if not ruta.exists():
        raise FileNotFoundError(
            f"No existe {ruta}. Corré primero: python -m training.generate_agent_dataset"
        )
    filas = []
    with ruta.open(encoding="utf-8") as fh:
        for linea in fh:
            linea = linea.strip()
            if linea:
                filas.append(json.loads(linea))
    return pd.DataFrame(filas)


def _construir_pipeline(C: float) -> Pipeline:
    vectorizador = FeatureUnion([
        ("palabras", TfidfVectorizer(
            analyzer="word",
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=1,
            lowercase=True,
            strip_accents="unicode",
        )),
        ("caracteres", TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
            min_df=1,
            lowercase=True,
            strip_accents="unicode",
        )),
    ])
    clasificador = LogisticRegression(
        C=C,
        max_iter=2000,
        class_weight="balanced",
        random_state=42,
    )
    return Pipeline([("tfidf", vectorizador), ("clf", clasificador)])


def _top_k_accuracy(y_true, probabilidades: np.ndarray, clases: np.ndarray, k: int = 3) -> float:
    aciertos = 0
    for etiqueta, fila in zip(y_true, probabilidades):
        top = clases[np.argsort(fila)[::-1][:k]]
        aciertos += int(etiqueta in top)
    return aciertos / len(y_true)


def _metricas(y_true, y_pred, probabilidades, clases) -> dict:
    precision, recall, f1, soporte = precision_recall_fscore_support(
        y_true, y_pred, labels=clases, zero_division=0
    )
    por_clase = {
        clase: {
            "precision": round(float(precision[i]), 4),
            "recall": round(float(recall[i]), 4),
            "f1": round(float(f1[i]), 4),
            "soporte": int(soporte[i]),
        }
        for i, clase in enumerate(clases)
    }
    return {
        "n": int(len(y_true)),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "top_3_accuracy": round(float(_top_k_accuracy(y_true, probabilidades, clases, 3)), 4),
        "por_clase": por_clase,
        "matriz_confusion": confusion_matrix(y_true, y_pred, labels=list(clases)).tolist(),
    }


def entrenar(
    dataset_path: Path | None = None,
    salida: Path | None = None,
    seed: int = 42,
) -> dict:
    random.seed(seed)
    np.random.seed(seed)

    dataset_path = dataset_path or ARTIFACTS_DIR / "agent_dataset.jsonl"
    salida = salida or ARTIFACTS_DIR
    plots = salida / "plots"
    salida.mkdir(parents=True, exist_ok=True)
    plots.mkdir(parents=True, exist_ok=True)

    df = _cargar_dataset(dataset_path)
    train = df[df["split"] == "train"].copy()
    val = df[df["split"] == "val"].copy()
    test = df[df["split"] == "test"].copy()

    if train.empty or val.empty or test.empty:
        raise ValueError("El dataset no tiene filas en train/val/test.")

    x_train, y_train = train["mensaje"].tolist(), train["tool"].tolist()
    x_val, y_val = val["mensaje"].tolist(), val["tool"].tolist()
    x_test, y_test = test["mensaje"].tolist(), test["tool"].tolist()
    clases = np.array(sorted(df["tool"].unique()))

    # Barrido de C sobre validación (las plantillas de test siguen intactas).
    log = []
    mejor = None
    for C in (1.0, 3.0, 10.0, 30.0):
        modelo = _construir_pipeline(C)
        modelo.fit(x_train, y_train)
        acc_train = accuracy_score(y_train, modelo.predict(x_train))
        pred_val = modelo.predict(x_val)
        acc_val = accuracy_score(y_val, pred_val)
        f1_val = f1_score(y_val, pred_val, average="macro", zero_division=0)
        log.append({
            "C": C,
            "accuracy_train": round(float(acc_train), 4),
            "accuracy_val": round(float(acc_val), 4),
            "macro_f1_val": round(float(f1_val), 4),
        })
        print(f"C={C:<5} train acc {acc_train:.4f} | val acc {acc_val:.4f} | val macro-F1 {f1_val:.4f}")
        if mejor is None or f1_val > mejor[1]:
            mejor = (C, f1_val, modelo)

    mejor_C, mejor_f1, modelo = mejor
    print(f"\nMejor C={mejor_C} (val macro-F1 {mejor_f1:.4f})")

    # Evaluación final sobre test (plantillas no vistas en entrenamiento).
    proba_test = modelo.predict_proba(x_test)
    proba_val = modelo.predict_proba(x_val)
    pred_test = modelo.predict(x_test)
    pred_val = modelo.predict(x_val)
    clases_modelo = np.array(modelo.classes_)

    metricas_val = _metricas(y_val, pred_val, proba_val, clases_modelo)
    metricas_test = _metricas(y_test, pred_test, proba_test, clases_modelo)

    # Baseline trivial: predecir siempre la clase mayoritaria del train.
    mayoritaria = train["tool"].value_counts().idxmax()
    baseline_pred = [mayoritaria] * len(y_test)
    baseline = {
        "clase_mayoritaria": mayoritaria,
        "accuracy": round(float(accuracy_score(y_test, baseline_pred)), 4),
        "macro_f1": round(float(f1_score(y_test, baseline_pred, average="macro", zero_division=0)), 4),
    }

    # Persistencia del modelo.
    joblib.dump(modelo, salida / "tool_router.joblib")

    predicciones = test.copy()
    predicciones["prediccion"] = pred_test
    predicciones["confianza"] = proba_test.max(axis=1).round(4)
    for i, clase in enumerate(clases_modelo):
        predicciones[f"p_{clase}"] = proba_test[:, i].round(4)
    predicciones.to_csv(salida / "test_predictions.csv", index=False)

    pd.DataFrame(log).to_csv(salida / "training_log.csv", index=False)

    metricas = {
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "dataset": str(dataset_path),
        "seed": seed,
        "clases": list(clases_modelo),
        "filas_train": int(len(train)),
        "filas_val": int(len(val)),
        "filas_test": int(len(test)),
        "mejor_C": mejor_C,
        "barrido_C": log,
        "validacion": metricas_val,
        "test": metricas_test,
        "baseline_test": baseline,
        "nota": (
            "Dataset sintético con plantillas de test distintas a las de train. "
            "Las métricas miden generalización a frases nuevas, no rendimiento real."
        ),
    }
    (salida / "metrics.json").write_text(
        json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    model_card = {
        "nombre": "AgentSync Tool Router RF-DL-02",
        "version": "1.0.0",
        "tipo": "TF-IDF (palabras + char n-gramas) + regresión logística",
        "tarea": (
            "Predecir qué herramienta del agente (tools.py) conviene usar para un "
            "mensaje: consultar_historial, consultar_metas_activas, guardar_meta, "
            "analizar_patron_cumplimiento o ninguna."
        ),
        "datos": {
            "origen": "Sintético reproducible generado por training/generate_agent_dataset.py",
            "semilla": seed,
            "train": int(len(train)),
            "val": int(len(val)),
            "test": int(len(test)),
            "split": "plantillas de test reservadas, nunca vistas en entrenamiento",
            "advertencia": (
                "No son interacciones reales. No se usó LoRA ni fine-tuning de un LLM. "
                "El agente en producción sigue usando Claude vía API; este router es "
                "un prior de selección de herramienta."
            ),
        },
        "metricas_test": metricas_test,
        "baseline_test": baseline,
        "limitaciones": [
            "Dataset sintético por plantillas; el lenguaje real es más diverso.",
            "El router elige UNA herramienta; el agente real puede encadenar varias.",
            "No reemplaza a Claude: es una señal adicional de enrutamiento.",
            "No se hizo fine-tuning de un LLM (no hay LoRA ni GPU cloud).",
        ],
        "uso": (
            "app/tool_router.py carga tool_router.joblib y expone predecir_tool(). "
            "agent.py lo usa como sugerencia blanda antes de llamar a Claude."
        ),
    }
    (salida / "model_card.json").write_text(
        json.dumps(model_card, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    _graficar(metricas_test, clases_modelo, plots)

    print("\nMétricas de test (plantillas no vistas):")
    print(json.dumps(metricas_test, indent=2, ensure_ascii=False))
    print("\nBaseline (clase mayoritaria):")
    print(json.dumps(baseline, indent=2, ensure_ascii=False))
    print(f"\nArtefactos guardados en: {salida}")
    return metricas


def _graficar(metricas_test: dict, clases: np.ndarray, plots: Path) -> None:
    # Matriz de confusión
    matriz = np.array(metricas_test["matriz_confusion"])
    fig, ax = plt.subplots(figsize=(7.5, 6.5))
    im = ax.imshow(matriz, cmap="Blues")
    ax.set_xticks(range(len(clases)), clases, rotation=35, ha="right")
    ax.set_yticks(range(len(clases)), clases)
    ax.set_xlabel("Predicción")
    ax.set_ylabel("Real")
    ax.set_title("Router de tools — matriz de confusión (test)")
    for i in range(len(clases)):
        for j in range(len(clases)):
            ax.text(
                j, i, str(matriz[i, j]), ha="center", va="center",
                color="white" if matriz[i, j] > matriz.max() / 2 else "black",
            )
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout()
    fig.savefig(plots / "confusion_matrix.png", dpi=150)
    plt.close(fig)

    # F1 por clase
    nombres = list(metricas_test["por_clase"].keys())
    f1s = [metricas_test["por_clase"][n]["f1"] for n in nombres]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(nombres, f1s, color="tab:blue")
    ax.set_ylim(0, 1)
    ax.set_ylabel("F1")
    ax.set_title("Router de tools — F1 por clase (test)")
    ax.tick_params(axis="x", rotation=30)
    for i, v in enumerate(f1s):
        ax.text(i, v + 0.02, f"{v:.3f}", ha="center")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(plots / "per_class_f1.png", dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Entrena el router de tools del agente.")
    parser.add_argument("--dataset", type=Path, default=None)
    parser.add_argument("--salida", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    entrenar(dataset_path=args.dataset, salida=args.salida, seed=args.seed)


if __name__ == "__main__":
    main()
