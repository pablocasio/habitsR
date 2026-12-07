"""
generate_agent_dataset.py — Dataset sintético para el router de herramientas
del agente (RF-DL-02).

Qué genera
----------
Un JSONL de ejemplos `mensaje -> herramienta`. Las herramientas son las
REALES de `app/tools.py`:

    consultar_historial
    consultar_metas_activas
    guardar_meta
    analizar_patron_cumplimiento

Más una clase `ninguna` para conversación casual, preguntas médicas o temas
fuera de alcance (donde el agente NO debe llamar una herramienta).

Por qué sintético y cómo se evita el autoengaño
-----------------------------------------------
El sistema real solo tiene 12 interacciones de seed; no alcanzan para
entrenar. Este generador crea frases por plantillas + slots.

Para que la evaluación sea honesta, las plantillas de **test son distintas**
de las de entrenamiento: el modelo tiene que generalizar a formas de hablar
que nunca vio, no memorizar strings. Aun así sigue siendo sintético y eso
debe declararse en el informe.

Uso (desde backend/):
    python -m training.generate_agent_dataset --seed 42
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "app" / "training_artifacts_agent"

HABITOS = ["agua", "ejercicio", "sueno", "comidas"]
HABITO_TEXTO = {
    "agua": ["agua", "hidratación", "litros de agua"],
    "ejercicio": ["ejercicio", "entrenamiento", "actividad física"],
    "sueno": ["sueño", "descanso", "horas de sueño"],
    "comidas": ["comidas", "alimentación", "comida"],
}

PREFIJOS = [
    "", "che ", "oye ", "hola, ", "puedes decirme ", "necesito saber ",
    "quiero saber ", "dime ", "cuéntame ", "me ayudas con esto: ",
]
SUFIJOS = [
    "", " por favor", " gracias", " para saber cómo voy",
    " y nada más", " cuando puedas", ", ¿va?",
]

# Para la clase `ninguna` NO se usan prefijos/sufijos que insinúen consultar
# datos ("necesito saber", "para saber cómo voy"), porque filtrarían la clase.
PREFIJOS_NEUTRO = ["", "che ", "oye ", "hola ", "buenas ", "mira ", "disculpa ", "perdona "]
SUFIJOS_NEUTRO = ["", " por favor", " gracias", " pues", " eh", " amigo", " oye"]


# ──────────────────────────────────────────────────────────────
# Plantillas de ENTRENAMIENTO
# ──────────────────────────────────────────────────────────────
TEMPLATES_TRAIN = {
    "consultar_historial": [
        "como voy con {habito} esta semana",
        "muestrame lo que registre de {habito} los ultimos {dias} dias",
        "cuanto {habito} hice en {dias} dias",
        "dame mi historial de {habito}",
        "que registre ayer de {habito}",
        "ensename mis datos de {habito} de la semana",
        "cuanto llevo de {habito} estos dias",
        "revisa mis registros de {habito} del ultimo mes",
        "como vienen mis numeros de {habito}",
        "necesito ver mi progreso de {habito}",
    ],
    "consultar_metas_activas": [
        "cuales son mis metas activas",
        "cuanta {habito} debo cumplir al dia",
        "cual es mi objetivo de {habito}",
        "recuerdame mis metas de {habito}",
        "que meta tengo fijada para {habito}",
        "dime mis objetivos actuales",
        "cuanto es mi meta de {habito}",
        "que tengo que alcanzar en {habito}",
        "cuales son mis numeros objetivo de {habito}",
        "muestrame las metas que tengo activas",
    ],
    "guardar_meta": [
        "quiero tomar {n} litros de agua",
        "ponme la meta de agua en {n} litros",
        "cambia mi objetivo de ejercicio a {n} minutos",
        "fija mi meta de sueno en {n} horas",
        "quiero {n} comidas al dia como objetivo",
        "actualiza mi meta de {habito} a {n}",
        "define mi objetivo de {habito} en {n}",
        "a partir de hoy quiero {n} de {habito}",
        "sube mi meta de agua a {n} litros",
        "baja mi objetivo de ejercicio a {n} minutos",
        "pon mi meta de sueno en {n} horas",
        "quiero que mi meta de comidas sea {n}",
    ],
    "analizar_patron_cumplimiento": [
        "analiza mi tendencia de {habito}",
        "estoy mejorando en {habito}",
        "detecta si baje el {habito}",
        "por que vengo cayendo con {habito}",
        "hay algun patron en mi {habito}",
        "como viene la tendencia de mi {habito}",
        "revisa si mi {habito} esta empeorando",
        "analiza mi progreso de {habito} y dime la tendencia",
        "que patron ves en mi {habito}",
        "estoy teniendo una racha mala con {habito}",
        "compara mi {habito} reciente con los dias anteriores",
        "dime si mi {habito} sube o baja",
    ],
    "ninguna": [
        "hola",
        "como estas",
        "gracias",
        "quien eres",
        "que puedes hacer",
        "cuentame un chiste",
        "me duele la cabeza, que tomo",
        "tengo fiebre, es grave",
        "que opinas del clima",
        "cuanto es 2 mas 2",
        "buenos dias",
        "adios",
        "me recomiendas una pelicula",
        "como se llama el presidente",
        "tengo ansiedad, que hago",
        "dime algo bonito",
        "que hora es",
        "cual es tu color favorito",
        "me siento cansado hoy",
        "tengo un examen y estoy nervioso",
        "que puedo cocinar rapido",
        "hablame de tus hobbies",
        "eres un robot",
        "como te llamas",
        "que dia es hoy",
        "me ayudas con una tarea de matematicas",
        "quiero aprender ingles",
        "que es una alimentacion saludable",
        "tengo dolor de espalda, que hago",
        "me siento solo",
    ],
}

# ──────────────────────────────────────────────────────────────
# Plantillas de TEST (no vistas en entrenamiento)
# ──────────────────────────────────────────────────────────────
TEMPLATES_TEST = {
    "consultar_historial": [
        "che, que tal viene mi {habito} en los ultimos {dias} dias",
        "necesito un resumen de mi {habito} de la semana",
        "podrias mostrarme cuanto {habito} registre ayer",
        "hazme un repaso de mis datos de {habito}",
        "quiero ver como estuve de {habito} este mes",
        "que numeros tengo de {habito} ultimamente",
    ],
    "consultar_metas_activas": [
        "recordarme cual es el objetivo que tengo de {habito}",
        "que valor debo alcanzar en {habito} segun mis metas",
        "podrias decirme mis metas vigentes",
        "cuales son los objetivos que tengo cargados",
        "consulta que meta tengo para {habito}",
        "que objetivo de {habito} tengo definido",
    ],
    "guardar_meta": [
        "me gustaria fijar {n} de {habito} como meta",
        "quiero cambiar el objetivo de {habito} a {n}",
        "anota que mi nueva meta de {habito} es {n}",
        "actualizame el objetivo de {habito} a {n}",
        "a partir de ahora mi meta de {habito} sera {n}",
        "registra {n} como objetivo de {habito}",
    ],
    "analizar_patron_cumplimiento": [
        "me puedes analizar como viene mi {habito}",
        "quiero saber si tengo una tendencia fea en {habito}",
        "detectame patrones raros en mi {habito}",
        "fijate si mi {habito} viene en picada",
        "hazme un analisis de la evolucion de mi {habito}",
        "ves alguna anomalia en mi {habito}",
    ],
    "ninguna": [
        "hola, que tal tu dia",
        "me cuentas algo interesante",
        "tengo dolor de estomago, que puedo tomar",
        "cual es la capital de Francia",
        "recomiendame una serie",
        "como me puedo relajar del estres",
        "buenas noches, hasta manana",
        "que es la inteligencia artificial",
        "me siento triste, que hago",
        "dime un dato curioso",
    ],
}


def _rellenar(plantilla: str, rng: random.Random, tool: str) -> str:
    # El hábito referido depende de la plantilla: si usa {habito} es aleatorio;
    # si menciona un hábito concreto ("meta de comidas"), el valor debe ser
    # coherente con ESE hábito (no con uno distinto al azar).
    if "{habito}" in plantilla:
        habito = rng.choice(HABITOS)
    else:
        habito = "agua"
        for h, variantes in HABITO_TEXTO.items():
            if any(v in plantilla for v in variantes):
                habito = h
                break

    valor = rng.choice([1.5, 2, 2.5, 3, 3.5, 4])
    minutos = rng.choice([20, 30, 45, 60, 75, 90])
    horas = rng.choice([6, 7, 7.5, 8, 9])
    comidas = rng.choice([3, 4, 5])
    dias = rng.choice([3, 5, 7, 14, 30])

    if habito == "agua":
        n = valor
    elif habito == "ejercicio":
        n = minutos
    elif habito == "sueno":
        n = horas
    else:
        n = comidas

    texto = (
        plantilla
        .replace("{habito}", rng.choice(HABITO_TEXTO[habito]))
        .replace("{n}", str(n))
        .replace("{dias}", str(dias))
    )
    if tool == "ninguna":
        return rng.choice(PREFIJOS_NEUTRO) + texto + rng.choice(SUFIJOS_NEUTRO)
    return rng.choice(PREFIJOS) + texto + rng.choice(SUFIJOS)


def _generar_split(
    templates: dict[str, list[str]],
    n_por_clase: int,
    split: str,
    rng: random.Random,
    inicio_id: int,
) -> list[dict]:
    filas = []
    indice = inicio_id
    for tool, plantillas in templates.items():
        vistos = set()
        intentos = 0
        while len(vistos) < n_por_clase and intentos < n_por_clase * 40:
            intentos += 1
            plantilla = rng.choice(plantillas)
            mensaje = _rellenar(plantilla, rng, tool)
            mensaje = " ".join(mensaje.split())
            if mensaje in vistos:
                continue
            vistos.add(mensaje)
            filas.append({
                "id": indice,
                "mensaje": mensaje,
                "tool": tool,
                "split": split,
                "plantilla": plantilla,
            })
            indice += 1
    return filas


def generar(
    seed: int = 42,
    n_train: int = 500,
    n_val: int = 100,
    n_test: int = 150,
    salida: Path | None = None,
) -> dict:
    rng = random.Random(seed)
    salida = salida or ARTIFACTS_DIR
    salida.mkdir(parents=True, exist_ok=True)

    filas = []
    filas += _generar_split(TEMPLATES_TRAIN, n_train, "train", rng, 1)
    filas += _generar_split(TEMPLATES_TRAIN, n_val, "val", rng, len(filas) + 1)
    filas += _generar_split(TEMPLATES_TEST, n_test, "test", rng, len(filas) + 1)

    rng.shuffle(filas)
    for i, fila in enumerate(filas, start=1):
        fila["id"] = i

    ruta_jsonl = salida / "agent_dataset.jsonl"
    with ruta_jsonl.open("w", encoding="utf-8") as fh:
        for fila in filas:
            fh.write(json.dumps(fila, ensure_ascii=False) + "\n")

    ruta_csv = salida / "agent_dataset.csv"
    import csv

    with ruta_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["id", "mensaje", "tool", "split", "plantilla"])
        writer.writeheader()
        writer.writerows(filas)

    conteos = {}
    for fila in filas:
        clave = f"{fila['split']}/{fila['tool']}"
        conteos[clave] = conteos.get(clave, 0) + 1

    metadata = {
        "seed": seed,
        "total": len(filas),
        "por_split": {s: sum(1 for f in filas if f["split"] == s) for s in ("train", "val", "test")},
        "clases": sorted(TEMPLATES_TRAIN.keys()),
        "conteos_por_split_y_clase": conteos,
        "plantillas_train_por_clase": {k: len(v) for k, v in TEMPLATES_TRAIN.items()},
        "plantillas_test_por_clase": {k: len(v) for k, v in TEMPLATES_TEST.items()},
        "nota": (
            "Dataset 100% sintético. Las plantillas de test son distintas de las "
            "de entrenamiento para medir generalización a frases nuevas. "
            "No proviene de usuarios reales."
        ),
    }
    (salida / "agent_dataset_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("Dataset del router generado en:", salida)
    print("  total:", metadata["total"])
    print("  por split:", metadata["por_split"])
    for clase in metadata["clases"]:
        n = sum(1 for f in filas if f["tool"] == clase)
        print(f"  {clase}: {n}")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera el dataset sintético del router de tools.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-train", type=int, default=500)
    parser.add_argument("--n-val", type=int, default=100)
    parser.add_argument("--n-test", type=int, default=150)
    parser.add_argument("--salida", type=Path, default=None)
    args = parser.parse_args()
    generar(args.seed, args.n_train, args.n_val, args.n_test, args.salida)


if __name__ == "__main__":
    main()
