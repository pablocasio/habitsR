"""
train_recommender.py — Entrena el recomendador RF-DL-03.

Arquitectura implementada (la misma que declara el informe):
    Two-Tower (usuario + hábito) → vector de interacción → ranking MLP 128-64-32
    AdamW/Adam, lr=1e-3, batch=64, 30 épocas, dropout=0.2, BCE.

Salidas en app/training_artifacts/:
    recommender_model.pt   → pesos + configuración
    preprocessor.joblib    → one-hot encoders + escaladores
    metrics.json           → métricas reales de train/val/test
    model_card.json        → ficha honesta del modelo y sus límites
    training_log.csv       → pérdida/AUC por época
    test_predictions.csv   → predicciones del conjunto de test
    plots/*.png            → curvas, ROC, matriz de confusión, Precision@3

Uso (desde backend/):
    python -m training.generate_dataset
    python -m training.train_recommender
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
    brier_score_loss,
)
from torch import nn
from torch.utils.data import DataLoader, Dataset

# El módulo de features vive en app/ y se importa como top-level para que
# el joblib guarde `recommender_features.Preprocesador` (cargable también
# cuando uvicorn corre desde backend/app).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from recommender_features import (  # noqa: E402
    CATEGORICAL_ITEM,
    CATEGORICAL_USER,
    NUMERIC_ITEM,
    NUMERIC_USER,
    Preprocesador,
)
from recommender_model import TwoTowerRanker  # noqa: E402

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "app" / "training_artifacts"
PLOTS_DIR = ARTIFACTS_DIR / "plots"
HABITOS = ["agua", "ejercicio", "sueno", "comida"]


# ──────────────────────────────────────────────────────────────
# Modelo
# ──────────────────────────────────────────────────────────────

class ParesDataset(Dataset):
    def __init__(self, usuario: np.ndarray, item: np.ndarray, etiquetas: np.ndarray):
        self.usuario = torch.from_numpy(usuario)
        self.item = torch.from_numpy(item)
        self.etiquetas = torch.from_numpy(etiquetas.astype(np.float32))

    def __len__(self) -> int:
        return len(self.etiquetas)

    def __getitem__(self, indice: int):
        return self.usuario[indice], self.item[indice], self.etiquetas[indice]


# ──────────────────────────────────────────────────────────────
# Métricas
# ──────────────────────────────────────────────────────────────

def _precision_at_k(df: pd.DataFrame, scores: np.ndarray, k: int = 3) -> float:
    """Precision@3 por usuario-día, promediada. Hay 4 candidatos por grupo."""
    temporal = df[["id_usuario", "fecha", "label"]].copy()
    temporal["score"] = scores
    valores = []
    for _, grupo in temporal.groupby(["id_usuario", "fecha"], sort=False):
        top = grupo.sort_values("score", ascending=False).head(k)
        valores.append(float(top["label"].mean()))
    return float(np.mean(valores)) if valores else 0.0


def _ndcg_at_k(df: pd.DataFrame, scores: np.ndarray, k: int = 3) -> float:
    temporal = df[["id_usuario", "fecha", "label"]].copy()
    temporal["score"] = scores
    valores = []
    for _, grupo in temporal.groupby(["id_usuario", "fecha"], sort=False):
        ordenado = grupo.sort_values("score", ascending=False).head(k)
        dcg = sum(
            (2 ** int(label) - 1) / np.log2(posicion + 2)
            for posicion, label in enumerate(ordenado["label"].tolist())
        )
        ideal = grupo["label"].sort_values(ascending=False).head(k).tolist()
        idcg = sum(
            (2 ** int(label) - 1) / np.log2(posicion + 2)
            for posicion, label in enumerate(ideal)
        )
        valores.append(dcg / idcg if idcg > 0 else 0.0)
    return float(np.mean(valores)) if valores else 0.0


def calcular_metricas(
    df: pd.DataFrame,
    scores: np.ndarray,
    umbral: float = 0.5,
) -> dict:
    y = df["label"].to_numpy(dtype=int)
    pred = (scores >= umbral).astype(int)
    auc = float(roc_auc_score(y, scores)) if len(set(y.tolist())) > 1 else float("nan")
    matriz = confusion_matrix(y, pred, labels=[0, 1]).tolist()

    return {
        "n": int(len(y)),
        "positivos_reales": int(y.sum()),
        "tasa_positiva_real": round(float(y.mean()), 4),
        "tasa_positiva_predicha": round(float(pred.mean()), 4),
        "bce": round(float(-np.mean(
            y * np.log(np.clip(scores, 1e-7, 1 - 1e-7))
            + (1 - y) * np.log(np.clip(1 - scores, 1e-7, 1 - 1e-7))
        )), 4),
        "brier": round(float(brier_score_loss(y, scores)), 4),
        "auc_roc": round(auc, 4),
        "accuracy": round(float(accuracy_score(y, pred)), 4),
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "precision_at_3": round(_precision_at_k(df, scores, 3), 4),
        "ndcg_at_3": round(_ndcg_at_k(df, scores, 3), 4),
        "matriz_confusion": matriz,
    }


# ──────────────────────────────────────────────────────────────
# Entrenamiento
# ──────────────────────────────────────────────────────────────

def _evaluar(modelo, loader, criterio) -> tuple[float, np.ndarray, np.ndarray]:
    modelo.eval()
    perdidas, logits, etiquetas = [], [], []
    with torch.no_grad():
        for usuario, item, y in loader:
            salida = modelo(usuario, item)
            perdidas.append(float(criterio(salida, y).item()))
            logits.append(salida.numpy())
            etiquetas.append(y.numpy())
    logits_np = np.concatenate(logits) if logits else np.array([])
    etiquetas_np = np.concatenate(etiquetas) if etiquetas else np.array([])
    probabilidades = 1.0 / (1.0 + np.exp(-logits_np))
    return float(np.mean(perdidas)) if perdidas else 0.0, probabilidades, etiquetas_np


def entrenar(
    dataset_path: Path | None = None,
    salida: Path | None = None,
    epochs: int = 30,
    batch_size: int = 64,
    lr: float = 1e-3,
    dropout: float = 0.2,
    seed: int = 42,
) -> dict:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)

    dataset_path = dataset_path or ARTIFACTS_DIR / "recommender_dataset.csv"
    salida = salida or ARTIFACTS_DIR
    plots = salida / "plots"
    salida.mkdir(parents=True, exist_ok=True)
    plots.mkdir(parents=True, exist_ok=True)

    if not dataset_path.exists():
        raise FileNotFoundError(
            f"No existe {dataset_path}. Corré primero: python -m training.generate_dataset"
        )

    df = pd.read_csv(dataset_path)
    # Para entrenar solo usamos recomendaciones que el usuario realmente vio.
    # Las filas ocultas quedan para evaluar el ranking completo (contrafactual).
    df_train = df[(df["split"] == "train") & (df["mostrada"] == 1)].copy()
    df_val = df[(df["split"] == "val") & (df["mostrada"] == 1)].copy()
    df_test_mostradas = df[(df["split"] == "test") & (df["mostrada"] == 1)].copy()
    df_test_ranking = df[df["split"] == "test"].copy()

    if df_train.empty or df_val.empty or df_test_mostradas.empty:
        raise ValueError("El dataset no tiene filas suficientes en train/val/test.")

    preprocesador = Preprocesador().fit(df_train)
    x_user_train, x_item_train = preprocesador.transform(df_train)
    x_user_val, x_item_val = preprocesador.transform(df_val)
    x_user_test, x_item_test = preprocesador.transform(df_test_mostradas)
    x_user_rank, x_item_rank = preprocesador.transform(df_test_ranking)

    y_train = df_train["label"].to_numpy()
    y_val = df_val["label"].to_numpy()
    y_test = df_test_mostradas["label"].to_numpy()

    train_loader = DataLoader(
        ParesDataset(x_user_train, x_item_train, y_train),
        batch_size=batch_size,
        shuffle=True,
    )
    val_loader = DataLoader(
        ParesDataset(x_user_val, x_item_val, y_val),
        batch_size=batch_size,
        shuffle=False,
    )

    modelo = TwoTowerRanker(x_user_train.shape[1], x_item_train.shape[1], dropout=dropout)
    positivos = max(int(y_train.sum()), 1)
    negativos = max(int(len(y_train) - positivos), 1)
    criterio = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([negativos / positivos]))
    optimizador = torch.optim.Adam(modelo.parameters(), lr=lr)

    mejor_auc = -1.0
    mejor_epoca = 0
    mejor_estado = None
    paciencia = 8
    sin_mejora = 0
    log = []

    for epoca in range(1, epochs + 1):
        modelo.train()
        perdidas = []
        for usuario, item, y in train_loader:
            optimizador.zero_grad()
            logits = modelo(usuario, item)
            perdida = criterio(logits, y)
            perdida.backward()
            optimizador.step()
            perdidas.append(float(perdida.item()))

        perdida_train = float(np.mean(perdidas))
        perdida_val, prob_val, y_val_np = _evaluar(modelo, val_loader, criterio)
        auc_val = float(roc_auc_score(y_val_np, prob_val)) if len(set(y_val_np.tolist())) > 1 else 0.0

        log.append({
            "epoca": epoca,
            "loss_train": round(perdida_train, 5),
            "loss_val": round(perdida_val, 5),
            "auc_val": round(auc_val, 5),
        })
        print(
            f"Época {epoca:02d}/{epochs} | loss train {perdida_train:.4f} "
            f"| loss val {perdida_val:.4f} | AUC val {auc_val:.4f}"
        )

        if auc_val > mejor_auc:
            mejor_auc = auc_val
            mejor_epoca = epoca
            mejor_estado = {k: v.clone() for k, v in modelo.state_dict().items()}
            sin_mejora = 0
        else:
            sin_mejora += 1
            if sin_mejora >= paciencia:
                print(f"Early stopping en época {epoca} (sin mejora por {paciencia} épocas).")
                break

    if mejor_estado is not None:
        modelo.load_state_dict(mejor_estado)

    # Evaluación final con el mejor checkpoint.
    criterio_eval = nn.BCEWithLogitsLoss()
    _, prob_test, _ = _evaluar(
        modelo,
        DataLoader(ParesDataset(x_user_test, x_item_test, y_test), batch_size=batch_size),
        criterio_eval,
    )
    metricas_test = calcular_metricas(df_test_mostradas.reset_index(drop=True), prob_test)

    # Ranking completo (4 candidatos por usuario-día, incluye los no mostrados).
    modelo.eval()
    with torch.no_grad():
        scores_rank = torch.sigmoid(
            modelo(torch.from_numpy(x_user_rank), torch.from_numpy(x_item_rank))
        ).numpy()
    metricas_ranking = {
        "precision_at_3": round(_precision_at_k(df_test_ranking.reset_index(drop=True), scores_rank, 3), 4),
        "ndcg_at_3": round(_ndcg_at_k(df_test_ranking.reset_index(drop=True), scores_rank, 3), 4),
        "auc_roc": round(float(roc_auc_score(
            df_test_ranking["label"], scores_rank
        )), 4),
    }

    # Baselines para demostrar que el modelo aporta algo.
    heuristica = (
        df_test_ranking["deficit"].to_numpy()
        + 0.5 * df_test_ranking["goal_align"].to_numpy()
    )
    rng = np.random.default_rng(seed)
    azar = rng.random(len(df_test_ranking))
    baseline = {
        "heuristica_deficit": {
            "precision_at_3": round(_precision_at_k(df_test_ranking.reset_index(drop=True), heuristica, 3), 4),
            "auc_roc": round(float(roc_auc_score(df_test_ranking["label"], heuristica)), 4),
        },
        "aleatorio": {
            "precision_at_3": round(_precision_at_k(df_test_ranking.reset_index(drop=True), azar, 3), 4),
            "auc_roc": round(float(roc_auc_score(df_test_ranking["label"], azar)), 4),
        },
    }

    # Persistencia
    preprocesador.save(salida / "preprocessor.joblib")
    torch.save(
        {
            "state_dict": modelo.state_dict(),
            "config": {
                "user_dim": int(x_user_train.shape[1]),
                "item_dim": int(x_item_train.shape[1]),
                "dropout": dropout,
                "arquitectura": "two-tower + ranking MLP 128-64-32",
                "numericas_usuario": NUMERIC_USER,
                "categoricas_usuario": CATEGORICAL_USER,
                "numericas_item": NUMERIC_ITEM,
                "categoricas_item": CATEGORICAL_ITEM,
            },
        },
        salida / "recommender_model.pt",
    )

    log_df = pd.DataFrame(log)
    log_df.to_csv(salida / "training_log.csv", index=False)

    predicciones = df_test_ranking.copy()
    predicciones["score_modelo"] = scores_rank
    predicciones.to_csv(salida / "test_predictions.csv", index=False)

    metricas = {
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "dataset": str(dataset_path),
        "seed": seed,
        "epocas_configuradas": epochs,
        "mejor_epoca": mejor_epoca,
        "mejor_auc_val": round(float(mejor_auc), 4),
        "filas_train": int(len(df_train)),
        "filas_val": int(len(df_val)),
        "filas_test_mostradas": int(len(df_test_mostradas)),
        "filas_test_ranking": int(len(df_test_ranking)),
        "test_mostradas": metricas_test,
        "test_ranking_contrafactual": metricas_ranking,
        "baselines_ranking": baseline,
        "hiperparametros": {
            "arquitectura": "Two-Tower + ranking MLP (128-64-32)",
            "optimizador": "Adam",
            "lr": lr,
            "batch_size": batch_size,
            "dropout": dropout,
            "loss": "BCEWithLogitsLoss con pos_weight",
            "epocas_max": epochs,
            "early_stopping_paciencia": paciencia,
        },
    }
    (salida / "metrics.json").write_text(
        json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    model_card = {
        "nombre": "AgentSync Recommender RF-DL-03",
        "version": "1.0.0",
        "tipo": "Two-Tower + ranking MLP",
        "tarea": "Rankear hábitos candidatos (agua, ejercicio, sueño, comida) y estimar probabilidad de que el usuario aplique la recomendación.",
        "datos": {
            "origen": "Sintético reproducible generado por training/generate_dataset.py",
            "usuarios": int(df["id_usuario"].nunique()),
            "filas": int(len(df)),
            "semilla": seed,
            "split": "temporal: días 8-21 train, 22-26 val, 27-30 test",
            "advertencia": (
                "No son datos reales de usuarios. El informe debe declararlo así. "
                "No se usó Food-101 ni ningún dataset público para este modelo."
            ),
        },
        "metricas_test": metricas_test,
        "metricas_ranking": metricas_ranking,
        "limitaciones": [
            "El dataset es sintético; las métricas demuestran el pipeline, no el rendimiento en producción.",
            "Con usuarios reales haría falta recolectar feedback aplicada/ignorada durante varias semanas.",
            "El modelo rankea 4 hábitos; no genera el texto de la recomendación (eso lo hace el LLM).",
            "No se debe presentar como un modelo entrenado con datos reales de salud.",
        ],
        "uso": "app/recommender.py carga estos artefactos y expone rank_habits(). recommendations.py usa el ranking como prioridad para el LLM.",
    }
    (salida / "model_card.json").write_text(
        json.dumps(model_card, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    _graficar(log_df, df_test_ranking, scores_rank, prob_test, y_test, baseline, plots)

    print("\nMétricas de test (mostradas):")
    print(json.dumps(metricas_test, indent=2, ensure_ascii=False))
    print("\nRanking contrafactual (4 candidatos):")
    print(json.dumps(metricas_ranking, indent=2, ensure_ascii=False))
    print("\nBaselines:")
    print(json.dumps(baseline, indent=2, ensure_ascii=False))
    print(f"\nArtefactos guardados en: {salida}")
    return metricas


def _graficar(
    log: pd.DataFrame,
    df_ranking: pd.DataFrame,
    scores_ranking: np.ndarray,
    prob_test: np.ndarray,
    y_test: np.ndarray,
    baseline: dict,
    plots: Path,
) -> None:
    # 1. Curvas de entrenamiento
    fig, ejes = plt.subplots(1, 2, figsize=(11, 4))
    ejes[0].plot(log["epoca"], log["loss_train"], label="Train")
    ejes[0].plot(log["epoca"], log["loss_val"], label="Validación")
    ejes[0].set_title("Pérdida BCE por época")
    ejes[0].set_xlabel("Época")
    ejes[0].set_ylabel("Loss")
    ejes[0].legend()
    ejes[0].grid(alpha=0.3)
    ejes[1].plot(log["epoca"], log["auc_val"], color="tab:green")
    ejes[1].set_title("AUC-ROC en validación")
    ejes[1].set_xlabel("Época")
    ejes[1].set_ylabel("AUC")
    ejes[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(plots / "training_curves.png", dpi=150)
    plt.close(fig)

    # 2. Curva ROC del modelo y de la heurística
    y_rank = df_ranking["label"].to_numpy()
    heuristica = (
        df_ranking["deficit"].to_numpy()
        + 0.5 * df_ranking["goal_align"].to_numpy()
    )
    fig, ax = plt.subplots(figsize=(5.5, 5))
    for nombre, scores in (("Modelo", scores_ranking), ("Heurística déficit", heuristica)):
        fpr, tpr, _ = roc_curve(y_rank, scores)
        auc = roc_auc_score(y_rank, scores)
        ax.plot(fpr, tpr, label=f"{nombre} (AUC={auc:.3f})")
    ax.plot([0, 1], [0, 1], "k--", alpha=0.4)
    ax.set_xlabel("Falsos positivos")
    ax.set_ylabel("Verdaderos positivos")
    ax.set_title("Curva ROC — test")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(plots / "roc_curve.png", dpi=150)
    plt.close(fig)

    # 3. Matriz de confusión
    pred = (prob_test >= 0.5).astype(int)
    matriz = confusion_matrix(y_test, pred, labels=[0, 1])
    fig, ax = plt.subplots(figsize=(4.5, 4))
    im = ax.imshow(matriz, cmap="Blues")
    ax.set_xticks([0, 1], ["Ignorada", "Aplicada"])
    ax.set_yticks([0, 1], ["Ignorada", "Aplicada"])
    ax.set_xlabel("Predicción")
    ax.set_ylabel("Real")
    ax.set_title("Matriz de confusión — test")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(matriz[i, j]), ha="center", va="center",
                    color="white" if matriz[i, j] > matriz.max() / 2 else "black")
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout()
    fig.savefig(plots / "confusion_matrix.png", dpi=150)
    plt.close(fig)

    # 4. Precision@3: modelo vs baselines
    valores = [
        ("Modelo", _precision_at_k(df_ranking.reset_index(drop=True), scores_ranking, 3)),
        ("Heurística", baseline["heuristica_deficit"]["precision_at_3"]),
        ("Azar", baseline["aleatorio"]["precision_at_3"]),
    ]
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar([v[0] for v in valores], [v[1] for v in valores],
           color=["tab:blue", "tab:orange", "tab:gray"])
    ax.set_ylim(0, 1)
    ax.set_ylabel("Precision@3")
    ax.set_title("Ranking de hábitos — test")
    for i, (_, valor) in enumerate(valores):
        ax.text(i, valor + 0.02, f"{valor:.3f}", ha="center")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(plots / "precision_at_3.png", dpi=150)
    plt.close(fig)

    # 5. Distribución de scores por etiqueta
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(scores_ranking[y_rank == 0], bins=20, alpha=0.6, label="Ignorada")
    ax.hist(scores_ranking[y_rank == 1], bins=20, alpha=0.6, label="Aplicada")
    ax.set_xlabel("Probabilidad estimada")
    ax.set_ylabel("Cantidad de candidatos")
    ax.set_title("Distribución de scores — test")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(plots / "score_distribution.png", dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Entrena el recomendador RF-DL-03.")
    parser.add_argument("--dataset", type=Path, default=None)
    parser.add_argument("--salida", type=Path, default=None)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    entrenar(
        dataset_path=args.dataset,
        salida=args.salida,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        dropout=args.dropout,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
