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

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if api_key:
        try:
            return _generar_con_claude(api_key, perfil, historial, metas, id_usuario)
        except Exception:
            pass  # cae al respaldo de personalidad

    return _generar_respaldo(perfil, historial, metas, id_usuario)


def _generar_con_claude(api_key, perfil, historial, metas, id_usuario) -> list[dict]:
    client = Anthropic(api_key=api_key)

    prompt = (
        f"Perfil del usuario: {perfil}\n"
        f"Historial últimos 7 días: {historial}\n"
        f"Metas activas: {metas}\n\n"
        "Basándote en esto, generá recomendaciones personalizadas de hábitos saludables.\n"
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


def _generar_respaldo(perfil, historial, metas, id_usuario) -> list[dict]:
    """
    Recomendaciones con la voz de personalidad.py, construidas con los
    datos reales del historial. Usada cuando Claude no está disponible.
    """
    nombre = (perfil.get("nombre") or "amigo").split()[0]
    regs = historial.get("registros", [])
    metas_dict = {m["tipo_meta"]: m["valor_objetivo"] for m in metas.get("metas_activas", [])}

    def prom(col):
        vals = [r[col] for r in regs if r.get(col) is not None]
        return round(sum(vals) / len(vals), 2) if vals else None

    datos = {
        "agua":      (prom("agua_litros"), "agua_litros"),
        "ejercicio": (prom("minutos_ejercicio"), "minutos_ejercicio"),
        "sueno":     (prom("horas_sueno"), "horas_sueno"),
    }

    recs = []
    # prioriza el hábito con peor desempeño contra su meta
    huecos = []
    for hab, (promedio, _col) in datos.items():
        meta = metas_dict.get(habito_a_meta(hab))
        if promedio is not None and meta:
            huecos.append((promedio / meta, hab, promedio))
    huecos.sort()

    for _ratio, hab, promedio in huecos[:3]:
        unidad = {"agua": "L", "ejercicio": "min", "sueno": "h"}[hab]
        dato = f"un promedio de {promedio} {unidad} esta semana"
        recs.append({
            "tipo_habito": hab if hab != "sueno" else "sueno",
            "descripcion": mensaje_recomendacion(hab, nombre=nombre, dato=dato,
                                                 meta=f"{metas_dict.get(habito_a_meta(hab))} {unidad}"),
        })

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
    """Las claves de metas coinciden con los hábitos de personalidad."""
    return "sueno" if hab == "sueno" else hab
