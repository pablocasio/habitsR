# AgentSync — Correcciones al informe técnico y resultados reales

Este documento corrige el `Informe_Tecnico_AgentSync_Proyecto_Final` para que
refleje **lo que el repositorio realmente hace**. No reemplaza al informe: es
el anexo de honestidad que debe incorporarse (o usarse para reescribir los
capítulos III, IV y las capas 9-10).

Fecha de verificación: 2026-12-08.
Repositorio: `github.com/pablocasio/habitsR` (carpetas `frontend/` y `backend/`).

---

## 1. Resumen ejecutivo

- El **sistema de hábitos funciona**: login con bcrypt, onboarding, perfil,
  registro diario, metas, dashboard, alertas proactivas con APScheduler, chat
  con tool-calling sobre Claude, análisis de fotos con la API multimodal de
  Claude y un recomendador de hábitos **entrenado de verdad**.
- El **recomendador RF-DL-03 sí está implementado y entrenado**, pero con un
  **dataset sintético reproducible**. Sus métricas son reales *para ese
  dataset*, no evidencia de rendimiento con usuarios reales.
- **RF-DL-02 sí tiene un modelo entrenado**, pero **no es LoRA ni fine-tuning de
  un LLM**: es un **router de herramientas** (clasificador de intención TF-IDF +
  regresión logística) sobre un dataset sintético reproducible. El agente en
  producción sigue usando Claude vía API.
- **RF-DL-01 (visión) no se entrenó.** Funciona por inferencia con la API
  multimodal de Anthropic. No hay Food-101, ni CNN/ViT propia.
- **No existen** MongoDB, pgVector/Qdrant, Vertex AI, ONNX, Model Registry,
  Docker/Nginx de producción, rate limiting, monitoreo de drift ni widget
  embebible. Todo eso es propuesta, no implementación.

---

## 2. Tabla de afirmaciones del informe vs. realidad

| Afirmación del informe | Realidad verificada | Veredicto |
|---|---|---|
| 7 tablas SQLite, esquema relacional | `backend/app/database.py` + `agentsync.db` | ✅ real |
| Login con bcrypt | `auth.py` usa `bcrypt` (faltaba en `requirements.txt`, ya agregado) | ✅ real (corregido) |
| Onboarding, perfil, registro diario, metas, dashboard | Páginas React + endpoints FastAPI | ✅ real |
| Scheduler proactivo | APScheduler arranca en `main.py` | ✅ real |
| Chat con tool-calling | `agent.py` + `tools.py`, Claude API | ✅ real |
| Persistencia del chat en `interacciones_ia` | El chat usa memoria; la tabla solo la llenan los seeds | ❌ no persiste |
| Recomendador two-tower + ranking MLP | **Implementado y entrenado** (sintético) | ✅ real, con salvedad |
| Dataset RF-DL-03 de 7-30 días con feedback real | Dataset sintético de 400 usuarios × 30 días; el feedback real no existía | ⚠️ sintético |
| Feedback `aplicada/ignorada` | Antes solo `aplicada`; se agregó endpoint `ignorar` | ⚠️ parcial (corregido) |
| Visión con CNN/ViT propia + ONNX | `vision.py` usa la API multimodal de Claude | ❌ no hay red propia |
| Dataset Food-101 + USDA, 70/15/15 | No existe en el repo | ❌ inventado |
| Dataset JSONL de instrucción para el agente | No existe; hay 12 interacciones de seed | ❌ inventado |
| Preprocesamiento 224×224 + augmentation | No existe | ❌ inventado |
| Sentence-Transformers 384 | No existe | ❌ inventado |
| Vertex AI + GCS + Model Registry | No existe | ❌ inventado |
| LoRA rank=16, alpha=32, FP16 | No existe; se implementó un router TF-IDF + regresión logística | ❌ inventado (reemplazado) |
| MongoDB (4 colecciones) | No existe | ❌ inventado |
| pgVector/Qdrant + embeddings | No existe | ❌ inventado |
| Docker/Compose/Nginx de producción | No hay Dockerfiles | ❌ inventado |
| Rate limiting, anonimización, drift, reentreno | No existe | ❌ inventado |
| Widget `agentsync-widget.js` | No existe | ❌ inventado |
| Endpoint `/api/foto-comida` | Son `/api/comida/foto/analizar` y `/api/comida/foto/guardar` | ⚠️ nombre incorrecto |
| Reintento si confianza < 70% | `vision.py` devuelve `confianza`, nadie la usa | ❌ no existe |
| React 18 | `package.json` usa React 19 | ⚠️ desactualizado |
| "ML de patrones" | `ml_patrones.py` entrena una regresión lineal por request | ⚠️ parcial |

---

## 3. Datos reales que existían antes de entrenar

Extraído de `backend/app/agentsync.db`:

| Dato | Cantidad |
|---|---|
| Usuarios | 4 |
| `registros_diarios` | 37 (pablo 16, demo-mejoria 7, demo-pablo 7, demo-riesgo 7) |
| Metas | 22 |
| Recomendaciones | 351 (6 aplicadas, 345 pendientes) |
| Interacciones IA | 12 (todas de seeds) |
| Fotos de comida | 9 |
| Alertas | 523 |

Con este volumen **no se puede entrenar ni evaluar Deep Learning de forma
creíble**. Por eso el recomendador se entrenó con datos sintéticos y el informe
debe decirlo.

---

## 4. RF-DL-03: lo que sí se implementó

### 4.1 Dataset sintético reproducible

Generador: `backend/training/generate_dataset.py` (semilla 42, determinista).

| Propiedad | Valor |
|---|---|
| Usuarios | 400 |
| Días por usuario | 30 |
| Filas (usuario-día-hábito) | 36 800 |
| Train / Val / Test | 22 400 / 8 000 / 6 400 |
| Split | **temporal**: días 8-21 train, 22-26 val, 27-30 test |
| Tasa positiva global | 0.5408 |
| Candidatos por día | 4 (agua, ejercicio, sueño, comida), 3 mostrados + 1 contrafactual |

Reglas: cada día usa **solo días anteriores** (sin fuga de datos), hay datos
faltantes y días de recaída, y se guarda un candidato oculto para evaluar el
ranking completo de 4 hábitos.

### 4.2 Arquitectura y entrenamiento

Archivos compartidos entre train e inferencia:
`app/recommender_features.py`, `app/recommender_model.py`.

```
torre usuario (12 num + 4 cat) ──► 64 ─► 32 ─┐
                                             ├─ concat(u, i, u*i) ─► 128 ─► 64 ─► 32 ─► 1
torre hábito  (11 num + 1 cat) ──► 64 ─► 32 ─┘
```

- Optimizador Adam, `lr=1e-3`, batch 64, dropout 0.2
- Hasta 30 épocas con early stopping (paciencia 8 sobre AUC de validación)
- Pérdida `BCEWithLogitsLoss` con `pos_weight`
- Mejor época: 4; early stopping en época 12

Comandos (desde `backend/`, entorno con `requirements-ml.txt`):

```bash
.venv/bin/python -m training.generate_dataset --usuarios 400 --dias 30 --seed 42
.venv/bin/python -m training.train_recommender --epochs 30 --batch-size 64 --seed 42
```

### 4.3 Métricas reales (test)

**Recomendaciones mostradas** (4 800 filas, 63.5 % positivas):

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

**Ranking contrafactual** (4 candidatos por usuario-día, 6 400 filas):

| Métrica | Valor |
|---|---|
| Precision@3 | **0.6654** |
| NDCG@3 | 0.9192 |
| AUC-ROC | **0.9412** |

**Baselines:**

| Estrategia | Precision@3 | AUC-ROC |
|---|---|---|
| Modelo two-tower | **0.6654** | **0.9412** |
| Heurística de déficit | 0.6562 | 0.8963 |
| Azar | 0.5352 | 0.5113 |

Interpretación honesta: el modelo **supera** a la heurística de déficit y al
azar, y cumple el umbral del informe (Precision@3 > 0.6). Pero la ventaja sobre
la heurística de déficit es pequeña (+0.009 en Precision@3), así que el ranking
sigue siendo mayormente explicable por el déficit del hábito.

### 4.4 Artefactos generados

En `backend/app/training_artifacts/`:

`recommender_model.pt`, `preprocessor.joblib`, `metrics.json`, `model_card.json`,
`training_log.csv`, `test_predictions.csv`, `recommender_dataset.csv`,
`synthetic_users.csv`, `synthetic_registros.csv`, `synthetic_metas.csv`,
`dataset_metadata.json` y `plots/` (curvas, ROC, matriz de confusión,
Precision@3, distribución de scores).

### 4.5 Integración en el sistema

- `app/recommender.py` → `rank_habits(id_usuario)` carga los artefactos.
- `app/recommendations.py` → usa el ranking como prior del prompt del LLM y
  para ordenar el respaldo por plantillas.
- `app/main.py` → nuevos endpoints:
  - `GET /api/recomendaciones/{id_usuario}/ranking`
  - `GET /api/recomendaciones/modelo/metricas`
  - `POST /api/recomendaciones/{id_recomendacion}/ignorar` (feedback negativo)
- Si faltan los artefactos o PyTorch, el ranking se ignora y la app sigue
  funcionando (degradación elegante).

---

## 5. RF-DL-02: router de herramientas (lo que sí se implementó)

El informe original prometía "Transformer + LoRA". Con 4 GB de VRAM, ~2 GB de
RAM libre y `torch` CPU-only, afinar un LLM pequeño no es más rápido ni
defendible. Se implementó, en cambio, un **router de herramientas**: un
clasificador de intención que predice qué herramienta de `tools.py` conviene
para un mensaje. **El agente en producción sigue usando Claude vía API**; el
router es un prior blando, no el modelo que responde.

### 5.1 Dataset sintético reproducible

Generador: `backend/training/generate_agent_dataset.py` (semilla 42).

| Propiedad | Valor |
|---|---|
| Filas totales | 3 750 |
| Train / Val / Test | 2 500 / 500 / 750 |
| Clases | `consultar_historial`, `consultar_metas_activas`, `guardar_meta`, `analizar_patron_cumplimiento`, `ninguna` |
| Ejemplos por clase | 750 |
| Split | **plantillas de test distintas** de las de train (miden generalización) |

### 5.2 Modelo y entrenamiento

`TF-IDF(palabras 1-2 + char_wb 3-5)` + regresión logística multinomial con
`class_weight="balanced"`. Se barre `C ∈ {1, 3, 10, 30}` sobre validación; el
test queda intacto hasta la evaluación final.

```bash
.venv/bin/python -m training.generate_agent_dataset --seed 42
.venv/bin/python -m training.train_agent_router --seed 42
```

### 5.3 Métricas reales (test, plantillas no vistas)

| Métrica | Modelo | Baseline (clase mayoritaria) |
|---|---|---|
| Accuracy | **0.9400** | 0.2000 |
| Macro-F1 | **0.9409** | 0.0667 |
| Top-3 accuracy | **1.0000** | — |

La validación da accuracy 1.0 porque reutiliza plantillas de train; la métrica
honesta es **test = 0.94**. La confusión principal es entre
`consultar_historial` y `consultar_metas_activas`, y entre `guardar_meta` y
`consultar_metas_activas` (lenguaje ambiguo sobre metas).

### 5.4 Artefactos e integración

En `backend/app/training_artifacts_agent/`: `tool_router.joblib`, `metrics.json`,
`model_card.json`, `training_log.csv`, `test_predictions.csv`, el dataset y
`plots/` (matriz de confusión, F1 por clase).

- `app/tool_router.py` → `predecir_tool()`, `router_disponible()`, `metricas_router()`.
- `app/agent.py` → sugerencia blanda en el system prompt (solo si
  `tool != "ninguna"` y `confianza ≥ 0.5`); Claude decide al final.
- `app/main.py` → `POST /api/agente/router` y `GET /api/agente/router/metricas`.
- Si faltan los artefactos, la app sigue funcionando (degradación elegante).

### 5.5 Limitaciones

1. Dataset sintético por plantillas; el lenguaje real es más diverso.
2. El router elige **una** herramienta; el agente real encadena varias.
3. **No es LoRA ni fine-tuning**; no reemplaza a Claude.
4. Las métricas miden generalización a plantillas nuevas, no rendimiento real.

---

## 6. Texto de reemplazo sugerido para el informe

### 6.1 Para la sección 3.1.1 (caracterización del dataset)

> El proyecto implementó un dataset **sintético reproducible** para el
> recomendador RF-DL-03, generado con semilla 42 (400 usuarios × 30 días =
> 36 800 filas usuario-día-hábito). La división es **temporal** (días 8-21
> train, 22-26 validación, 27-30 test) para evitar fuga de información: las
> features de un día solo usan días anteriores. Las etiquetas de feedback
> (aplicada/ignorada) son simuladas. **No se usó Food-101, USDA ni datos
> reales de usuarios** para este modelo; los datasets de visión e instrucción
> para fine-tuning descritos en la versión anterior del informe no llegaron a
> construirse (solo se construyó un dataset sintético de enrutamiento de tools
> para RF-DL-02).

### 6.2 Para la tabla 3.2 (modelos)

| Modelo | Implementación real | Entrenamiento |
|---|---|---|
| RF-DL-01 Visión | `vision.py` con API multimodal de Claude | **Sin fine-tuning** (modelo preentrenado vía API) |
| RF-DL-02 Agente | `agent.py` + `tools.py` con tool-calling de Claude; router de tools entrenado | **Router sí entrenado** (TF-IDF + regresión logística, sintético); **el LLM no** |
| RF-DL-03 Recomendador | Two-Tower + MLP 128-64-32 (PyTorch) | **Sí**, con dataset sintético reproducible |
| Patrones | `ml_patrones.py` (regresión lineal por request) | Modelo ligero, no persistido |

### 6.3 Para RF-DL-03 en el capítulo IV

> El recomendador se entrenó con PyTorch (CPU; no se usó Vertex AI ni GPU
> cloud). Arquitectura two-tower con embeddings de usuario y hábito, fusión
> por producto elemento a elemento y MLP de ranking 128-64-32, optimizador
> Adam (lr=1e-3), batch 64, dropout 0.2 y BCE con `pos_weight`. En test
> alcanzó AUC-ROC 0.9412, Precision@3 0.6654 y NDCG@3 0.9192 sobre el ranking
> de 4 candidatos, superando a la heurística de déficit (P@3 0.6562) y al azar
> (P@3 0.5352). Estas métricas corresponden a datos sintéticos y deben leerse
> como validación del pipeline, no como rendimiento en producción.

### 6.4 Para RF-DL-02 en el capítulo IV

> Para el agente no se hizo fine-tuning ni LoRA de un LLM (el entorno no tenía
> VRAM/RAM suficiente y el agente sigue operando con Claude vía API). Se entrenó
> un **router de herramientas**: un clasificador de intención TF-IDF (palabras
> 1-2 + char n-gramas 3-5) con regresión logística multinomial, sobre un dataset
> sintético reproducible de 3 750 frases (semilla 42) construido desde los
> schemas reales de `tools.py`. Las plantillas de test son distintas de las de
> entrenamiento. En test alcanzó accuracy 0.94, macro-F1 0.9409 y Top-3 1.0,
> frente a 0.20 / 0.067 de un baseline mayoritario. El router actúa como prior
> blando de selección de herramienta; estas métricas validan el pipeline sobre
> datos sintéticos, no el rendimiento con usuarios reales.

---

## 7. Correcciones puntuales del código ya aplicadas

1. `requirements.txt`: se agregó `bcrypt>=4.0` (faltaba y `auth.py` lo importa)
   y `joblib>=1.3`.
2. Se agregó `requirements-ml.txt` con PyTorch/pandas/matplotlib para el
   entrenamiento y la inferencia del recomendador.
3. Se agregó `POST /api/recomendaciones/{id}/ignorar` y
   `marcar_recomendacion_ignorada()` en `database.py`, para poder recolectar
   feedback real a futuro.
4. Se documentó todo el pipeline en `backend/training/README.md`.
5. Se corrigió la normalización de `altura` (la BD real usa cm; el dataset,
   metros) en `recommender_features._altura_en_metros`.
6. Se acotaron las recomendaciones semanales a un máximo de 10 para evitar que
   cuentas sembradas queden fuera de distribución al inferir.
7. Se agregó el router de herramientas RF-DL-02:
   `training/generate_agent_dataset.py`, `training/train_agent_router.py`,
   `app/tool_router.py`, los endpoints `POST /api/agente/router` y
   `GET /api/agente/router/metricas`, y la sugerencia blanda en `agent.py`.

---

## 8. Qué falta para que el informe sea 100 % defendible

| Pendiente | Trabajo necesario |
|---|---|
| Datos reales para RF-DL-03 | Recolectar feedback aplicada/ignorada durante varias semanas y reentrenar |
| RF-DL-01 con red propia | Descargar un subset real (p. ej. Food-101) y hacer transfer learning |
| RF-DL-02 con fine-tuning | El router de tools ya existe y está entrenado; si se exige LoRA literal, requiere un LLM pequeño + más VRAM/GPU |
| Persistencia del chat | Guardar `interacciones_ia` en cada turno desde `main.py` |
| Infraestructura descrita | Implementar MongoDB/pgVector/Vertex AI/Docker **o** eliminarlas del informe |
| Widget, rate limiting, drift | Implementar **o** eliminar del informe |
| Endpoint de foto | Corregir el nombre a `/api/comida/foto/analizar` en el informe |
| Reintento por confianza < 70% | Implementarlo en `vision.py` o quitarlo del informe |

Mientras esos puntos no existan, el informe debe presentarlos como **trabajo
futuro**, no como funcionalidad entregada.
