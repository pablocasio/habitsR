# RF-DL-02 y RF-DL-03 — entrenamiento reproducible

Este directorio contiene los pipelines **reales** de los dos modelos entrenados
de AgentSync:

- **RF-DL-03 (recomendador de hábitos):** dataset sintético reproducible,
  entrenamiento PyTorch, evaluación y artefactos.
- **RF-DL-02 (router de herramientas del agente):** clasificador de intención
  TF-IDF + regresión logística que predice qué herramienta de `tools.py`
  conviene para un mensaje.

No es una maqueta: los scripts se ejecutan y generan los archivos que usa la
app. La sección de RF-DL-02 empieza más abajo, después de la de RF-DL-03.

> **Aviso de honestidad académica**
> Los datasets de ambos modelos son **100 % sintéticos y reproducibles**. No
> provienen de usuarios reales, ni de Food-101, ni de ningún dataset público.
> Las métricas de abajo demuestran que los pipelines funcionan, **no** que los
> modelos rindan en producción. Esto debe declararse así en el informe técnico.

---

## RF-DL-03 — Recomendador de hábitos

## Qué entrena

Un ranker **two-tower + MLP de ranking** que, para un usuario y un día, estima
la probabilidad de que el usuario **aplique** una recomendación de cada hábito
(`agua`, `ejercicio`, `sueño`, `comida`). El modelo **no redacta** el texto: eso
lo sigue haciendo el LLM. El modelo solo **ordena** qué hábitos priorizar.

Arquitectura (idéntica en entrenamiento e inferencia, en
`app/recommender_model.py`):

```
torre usuario (12 num + 4 cat) ──► 64 ─► 32 ─┐
                                             ├─ concat(u, i, u*i) ─► 128 ─► 64 ─► 32 ─► 1
torre hábito  (11 num + 1 cat) ──► 64 ─► 32 ─┘
```

- Optimizador: Adam, `lr=1e-3`
- Batch: 64
- Épocas máximas: 30 con early stopping (paciencia 8 sobre AUC de validación)
- Dropout: 0.2
- Pérdida: `BCEWithLogitsLoss` con `pos_weight`
- Semilla: 42

## Dataset sintético

Generado por `training/generate_dataset.py`:

| Propiedad | Valor |
|---|---|
| Usuarios | 400 |
| Días por usuario | 30 |
| Filas (usuario-día-hábito) | 36 800 |
| Train / Val / Test | 22 400 / 8 000 / 6 400 |
| Split | **temporal**: días 8-21 train, 22-26 val, 27-30 test |
| Tasa positiva global | 0.5408 |
| Hábitos por día | 4 candidatos; 3 "mostrados" + 1 contrafactual |

Reglas de diseño:

- Las features de un día **solo usan días anteriores** (no hay fuga de datos:
  la recomendación se genera al inicio del día).
- Hay datos faltantes y días de recaída para que el problema no sea trivial.
- Se guarda una fila contrafactual por día para evaluar el ranking completo de
  4 candidatos, no solo los 3 mostrados.

## Reproducir

Desde `backend/`, con un entorno que tenga las dependencias de
`requirements-ml.txt` (PyTorch, pandas, matplotlib):

```bash
# 1. Dataset sintético (determinista con seed 42)
.venv/bin/python -m training.generate_dataset --usuarios 400 --dias 30 --seed 42

# 2. Entrenamiento + evaluación + artefactos
.venv/bin/python -m training.train_recommender --epochs 30 --batch-size 64 --seed 42
```

Salida de ejemplo del entrenamiento (la real, no inventada):

```
Época 01/30 | loss train 0.2993 | loss val 0.2567 | AUC val 0.9268
...
Época 12/30 | loss train 0.2483 | loss val 0.2525 | AUC val 0.9262
Early stopping en época 12 (sin mejora por 8 épocas).
```

## Métricas reales (test)

Generadas por el script y guardadas en `app/training_artifacts/metrics.json`.

### Sobre recomendaciones mostradas (4 800 filas, 63.5 % positivas)

| Métrica | Valor |
|---|---|
| AUC-ROC | **0.9322** |
| Accuracy | 0.8452 |
| Precision | 0.9114 |
| Recall | 0.8375 |
| F1 | 0.8729 |
| BCE | 0.3325 |
| Brier | 0.1063 |
| Precision@3 | 0.6346 |
| NDCG@3 | 0.9250 |

### Ranking contrafactual (4 candidatos por usuario-día, 6 400 filas)

| Métrica | Valor |
|---|---|
| Precision@3 | **0.6654** |
| NDCG@3 | 0.9192 |
| AUC-ROC | **0.9412** |

### Baselines (mismo test contrafactual)

| Estrategia | Precision@3 | AUC-ROC |
|---|---|---|
| Modelo two-tower | **0.6654** | **0.9412** |
| Heurística de déficit | 0.6562 | 0.8963 |
| Azar | 0.5352 | 0.5113 |

El modelo supera a la heurística de déficit y muy claramente al azar. La
diferencia de Precision@3 contra la heurística es modesta (+0.009), así que en
el informe conviene decir que el modelo **mejora el ranking, pero el problema
sigue siendo mayormente explicable por el déficit del hábito**.

## Artefactos

En `app/training_artifacts/`:

| Archivo | Contenido |
|---|---|
| `recommender_model.pt` | pesos + configuración de la red |
| `preprocessor.joblib` | one-hot encoders + escaladores (ajustados solo con train) |
| `metrics.json` | métricas de train/val/test y baselines |
| `model_card.json` | ficha honesta del modelo y sus límites |
| `training_log.csv` | pérdida y AUC por época |
| `test_predictions.csv` | predicciones sobre el test contrafactual |
| `recommender_dataset.csv` | dataset sintético completo |
| `synthetic_users.csv`, `synthetic_registros.csv`, `synthetic_metas.csv` | tablas sintéticas con el esquema real |
| `dataset_metadata.json` | metadatos y trazabilidad de la generación |
| `plots/*.png` | curvas, ROC, matriz de confusión, Precision@3, distribución de scores |

Los `.csv` y `.pt`/`.joblib` están versionados a propósito para que la demo
funcione sin reentrenar. Si tu `.gitignore` ignora `*.joblib`, `*.pt` o `*.csv`,
verificá que no estén excluidos.

## Integración en la app

- `app/recommender.py` carga los artefactos y expone `rank_habits(id_usuario)`.
- `app/recommendations.py` usa ese ranking como **prior** para el prompt del LLM
  y para ordenar el respaldo por plantillas.
- `app/main.py` expone:
  - `GET /api/recomendaciones/{id_usuario}/ranking`
  - `GET /api/recomendaciones/modelo/metricas`
- Si faltan los artefactos o PyTorch, `rank_habits()` devuelve `[]` y la app
  sigue funcionando exactamente como antes (nunca se cae).

## Limitaciones que el informe debe reconocer

1. El dataset es sintético; las métricas no son evidencia de rendimiento real.
2. Las etiquetas `aplicada/ignorada` son simuladas con una función logística.
   El sistema real todavía no registra el estado `ignorada` (solo
   `pendiente`/`aplicada`).
3. El modelo rankea 4 hábitos; la redacción la hace Claude, no el modelo.
4. En datos reales hay **cambio de distribución**: la BD guarda `altura` en
   centímetros y el dataset en metros (se normaliza en
   `recommender_features._altura_en_metros`), y el volumen de recomendaciones
   históricas por usuario es distinto al sintético. Reentrenar con feedback
   real es trabajo futuro.
5. Con 4 GB de VRAM (RTX 3050) el modelo entrena en CPU sin problema por su
   tamaño; no se usó Vertex AI ni GPU cloud.

---

## RF-DL-02 — Router de herramientas del agente

### Qué es

Un **clasificador de intención** que, dado un mensaje del usuario, predice cuál
de las herramientas reales de `app/tools.py` conviene usar:

`consultar_historial` · `consultar_metas_activas` · `guardar_meta` ·
`analizar_patron_cumplimiento` · `ninguna` (no hace falta herramienta).

**No es LoRA ni fine-tuning de un LLM.** El informe original prometía
"Transformer + LoRA"; con 4 GB de VRAM, ~2 GB de RAM libre y `torch` CPU-only,
afinar un LLM pequeño no es más rápido ni defendible que este clasificador. El
agente en producción **sigue usando Claude vía API**; el router solo aporta un
*prior blando* de selección de herramienta que Claude puede ignorar.

### Dataset sintético

Generado por `training/generate_agent_dataset.py` (semilla 42, determinista),
desde plantillas + slots (hábito, valor, días) con los nombres reales de las
herramientas.

| Propiedad | Valor |
|---|---|
| Filas totales | 3 750 |
| Train / Val / Test | 2 500 / 500 / 750 |
| Clases | 5 (4 tools + `ninguna`), 750 ejemplos cada una |
| Split | **plantillas de test distintas** de las de train |

Las plantillas de **test nunca se ven en entrenamiento**, para que la métrica
mida generalización a formas nuevas de hablar y no memorización. Aun así el
dataset es sintético y eso debe declararse.

### Modelo y entrenamiento

`TF-IDF(palabras 1-2 + char_wb 3-5)` + regresión logística multinomial
(`class_weight="balanced"`). Se barre `C ∈ {1, 3, 10, 30}` sobre validación y se
elige el mejor macro-F1; el test queda intacto hasta la evaluación final.

### Reproducir

Desde `backend/` (solo requiere `scikit-learn`, `joblib`, `pandas`, `matplotlib`):

```bash
.venv/bin/python -m training.generate_agent_dataset --seed 42
.venv/bin/python -m training.train_agent_router --seed 42
```

### Métricas reales (test, plantillas no vistas)

En `app/training_artifacts_agent/metrics.json`:

| Métrica | Modelo | Baseline (clase mayoritaria) |
|---|---|---|
| Accuracy | **0.9400** | 0.2000 |
| Macro-F1 | **0.9409** | 0.0667 |
| Top-3 accuracy | **1.0000** | — |

F1 por clase (test): `analizar_patron_cumplimiento` 1.00, `consultar_historial`
0.91, `consultar_metas_activas` 0.88, `guardar_meta` 0.92, `ninguna` 1.00. La
confusión principal es entre `consultar_historial` y `consultar_metas_activas`
(22 casos) y entre `guardar_meta` y `consultar_metas_activas` (14 casos), que es
justo donde el lenguaje es ambiguo ("¿qué meta tengo?" vs. "quiero cambiar mi
meta").

> La validación da accuracy 1.0 porque reutiliza las plantillas de train; la
> métrica honesta es la de **test (0.94)**, que sí usa plantillas no vistas.

### Artefactos

En `app/training_artifacts_agent/`:

| Archivo | Contenido |
|---|---|
| `agent_dataset.jsonl` / `.csv` | dataset sintético (3750 filas) |
| `agent_dataset_metadata.json` | semilla, conteos, nota de honestidad |
| `tool_router.joblib` | pipeline TF-IDF + clasificador |
| `metrics.json` | métricas val/test y baseline |
| `model_card.json` | ficha honesta del modelo y sus límites |
| `training_log.csv` | barrido de `C` con accuracy/F1 |
| `test_predictions.csv` | predicciones del test con probabilidades |
| `plots/confusion_matrix.png`, `plots/per_class_f1.png` | gráficos |

### Integración en la app

- `app/tool_router.py` carga `tool_router.joblib` y expone `predecir_tool()`,
  `router_disponible()` y `metricas_router()`.
- `app/agent.py` lo usa como **sugerencia blanda** en el system prompt (solo si
  `tool != "ninguna"` y `confianza ≥ 0.5`); Claude sigue decidiendo.
- `app/main.py` expone:
  - `POST /api/agente/router` → `{tool, confianza, top3}`
  - `GET /api/agente/router/metricas`
- Si faltan los artefactos, `predecir_tool()` devuelve `None` y el agente
  funciona exactamente igual (degradación elegante).

### Limitaciones que el informe debe reconocer

1. Dataset sintético por plantillas; el lenguaje real es más diverso.
2. El router elige **una** herramienta; el agente real puede encadenar varias.
3. **No reemplaza a Claude**: es una señal adicional, no el modelo que responde.
4. **No se hizo fine-tuning ni LoRA** (no hay GPU cloud ni VRAM suficiente).
5. Las métricas miden generalización a plantillas nuevas, no rendimiento real.
