"""
recommendations.py — RF-01: Recomendación Inteligente de Hábitos.

A diferencia del chat normal (donde Claude responde en texto libre),
acá FORZAMOS que la respuesta sea JSON estructurado y validable —
usando tool_choice para obligar a Claude a "llenar un formulario" en
vez de redactar párrafos. Esto es el equivalente práctico al "JSON
Mode" que pedía la especificación técnica.

Cambio de personalidad: el prompt pide citar un dato concreto del
historial en cada recomendación (few-shot), y si la API no está
disponible se generan recomendaciones con las plantillas de
personalidad.py como respaldo — el módulo nunca falla.
"""

import os

from anthropic import Anthropic

from database import guardar_recomendaciones, obtener_perfil_usuario
from personalidad import mensaje_recomendacion
from recommender import rank_habits
from tools import consultar_historial, consultar_metas_activas

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6")

TOOL_ENTREGAR_RECOMENDACION = {
    "name": "entregar_recomendaciones",
    "description": "Entrega entre 2 y 3 recomendaciones personalizadas de hábitos saludables.",
    "input_schema": {
        "type": "object",
        "properties": {
            "recomendaciones": {
                "type": "array",
                "minItems": 2,
                "maxItems": 3,
                "items": {
                    "type": "object",
                    "properties": {
                        "tipo_habito": {
                            "type": "string",
                            "enum": ["agua", "comida", "sueno", "ejercicio"],
                        },
                        "descripcion": {
                            "type": "string",
                            "description": "La recomendación en 1-2 oraciones, tono cálido, sin markdown.",
                        },
                    },
                    "required": ["tipo_habito", "descripcion"],
                },
            }
        },
        "required": ["recomendaciones"],
    },
}

_EJEMPLO_TONO = (
    "Pablo, vi que el miércoles bajaste a 0.9L justo el día de 50 min de ejercicio. "
    "Tú entrenas en las mañanas: 500 ml apenas despiertes y 250 más en el calentamiento."
)


def generar_recomendaciones(id_usuario: str) -> list[dict]:
    """
    PERCIBE  → perfil + historial + metas del usuario (el entorno real)
    DECIDE   → Claude analiza y arma 2-3 sugerencias basadas en eso
    ACTÚA    → se guardan estructuradas en la tabla `recomendaciones`

    A diferencia del chat, acá NO hay tool-calling de ida y vuelta —
    le damos el contexto ya armado (porque sabemos que SIEMPRE lo va
    a necesitar para esta tarea puntual) y forzamos el formato de salida.

    Si Claude no está disponible (sin API key / sin créditos / sin red),
    cae a recomendaciones generadas con las plantillas de personalidad.
    """
    perfil = obtener_perfil_usuario(id_usuario) or {}
    historial = consultar_historial(id_usuario, dias=7)
    metas = consultar_metas_activas(id_usuario)

    # RF-DL-03: ranking de hábitos según el modelo two-tower + MLP.
    # Si los artefactos no están disponibles devuelve [] y el flujo sigue
    # exactamente como antes (el modelo es un prior, no un requisito).
    ranking = rank_habits(id_usuario)

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if api_key:
        try:
            return _generar_con_claude(api_key, perfil, historial, metas, id_usuario, ranking)
        except Exception:
            pass  # cae al respaldo de personalidad

    return _generar_respaldo(perfil, historial, metas, id_usuario, ranking)


def _resumen_ranking(ranking: list[dict]) -> str:
    """Convierte el score del modelo en una línea legible para el prompt."""
    if not ranking:
        return "No disponible (el modelo de ranking no cargó)."
    orden = ", ".join(
        f"{r['habito']} ({r['probabilidad']:.2f})" for r in ranking
    )
    return f"Prioridad estimada por el modelo RF-DL-03, de mayor a menor: {orden}."


def _generar_con_claude(api_key, perfil, historial, metas, id_usuario, ranking=None) -> list[dict]:
    client = Anthropic(api_key=api_key)

    prompt = (
        f"Perfil del usuario: {perfil}\n"
        f"Historial últimos 7 días: {historial}\n"
        f"Metas activas: {metas}\n"
        f"{_resumen_ranking(ranking or [])}\n\n"
        "Basándote en esto, generá recomendaciones personalizadas de hábitos saludables.\n"
        "Cuando el modelo de ranking proponga un orden, respetá ese orden de prioridad\n"
        "salvo que el historial muestre una razón fuerte para cambiarlo.\n"
        f"Tono obligatorio: cálido y cercano, y CADA recomendación debe citar un dato concreto "
        f"del historial. Ejemplo de estilo: {_EJEMPLO_TONO}"
    )

    response = client.messages.create(
        model=MODEL,
        max_tokens=400,
        tools=[TOOL_ENTREGAR_RECOMENDACION],
        tool_choice={"type": "tool", "name": "entregar_recomendaciones"},
        messages=[{"role": "user", "content": prompt}],
    )

    tool_block = next(b for b in response.content if b.type == "tool_use")
    recomendaciones = tool_block.input["recomendaciones"]

    guardar_recomendaciones(id_usuario, recomendaciones)
    return recomendaciones


def _generar_respaldo(perfil, historial, metas, id_usuario, ranking=None) -> list[dict]:
    """
    Recomendaciones con la voz de personalidad.py, construidas con los
    datos reales del historial. Usada cuando Claude no está disponible.

    Si el modelo RF-DL-03 está cargado, el orden de los hábitos lo decide
    su probabilidad estimada; si no, se usa el déficit contra la meta.
    """
    nombre = (perfil.get("nombre") or "amigo").split()[0]
    regs = historial.get("registros", [])
    metas_dict = {m["tipo_meta"]: m["valor_objetivo"] for m in metas.get("metas_activas", [])}

    def prom(col):
        vals = [r[col] for r in regs if r.get(col) is not None]
        return round(sum(vals) / len(vals), 2) if vals else None

    datos = {
        "agua":      (prom("agua_litros"), "L"),
        "ejercicio": (prom("minutos_ejercicio"), "min"),
        "sueno":     (prom("horas_sueno"), "h"),
        "comida":    (prom("comidas_realizadas"), "comidas"),
    }

    # Orden: ranking del modelo si existe; si no, déficit contra la meta.
    orden = [r["habito"] for r in (ranking or []) if r.get("habito") in datos]
    if not orden:
        huecos = []
        for hab, (promedio, _unidad) in datos.items():
            meta = metas_dict.get(habito_a_meta(hab))
            if promedio is not None and meta:
                huecos.append((promedio / meta, hab))
        huecos.sort()
        orden = [hab for _ratio, hab in huecos]

    recs = []
    for hab in orden:
        promedio, unidad = datos[hab]
        if promedio is None:
            continue
        dato = f"un promedio de {promedio} {unidad}".strip()
        recs.append({
            "tipo_habito": hab,
            "descripcion": mensaje_recomendacion(
                habito_a_template(hab), nombre=nombre, dato=dato,
                meta=f"{metas_dict.get(habito_a_meta(hab), '')} {unidad}".strip(),
            ),
        })
        if len(recs) == 3:
            break

    if not recs:  # usuario sin historial: consejo general con voz propia
        recs = [
            {"tipo_habito": "agua",
             "descripcion": mensaje_recomendacion("agua", nombre=nombre, dato="que todavía no hay registros", meta="")},
            {"tipo_habito": "ejercicio",
             "descripcion": mensaje_recomendacion("ejercicio", nombre=nombre, dato="que todavía no hay registros", meta="")},
        ]

    guardar_recomendaciones(id_usuario, recs)
    return recs


def habito_a_meta(hab: str) -> str:
    """El modelo usa 'comida'; la tabla de metas usa 'comidas'."""
    return {"comida": "comidas"}.get(hab, hab)


def habito_a_template(hab: str) -> str:
    """Las plantillas de personalidad usan 'comidas' en plural."""
    return {"comida": "comidas"}.get(hab, hab)
