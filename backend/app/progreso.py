"""
progreso.py — Módulo de progreso diario, semanal y mensual.

Endpoints:
  GET /api/progreso/diario/{id_usuario}?fecha=YYYY-MM-DD
  GET /api/progreso/semanal/{id_usuario}?hasta=YYYY-MM-DD
  GET /api/progreso/mensual/{id_usuario}?mes=YYYY-MM

Todos comparan contra las METAS ACTIVAS del usuario en la base de datos.
"""

from datetime import date, timedelta

from fastapi import APIRouter

from database import get_connection

router = APIRouter(prefix="/api/progreso", tags=["progreso"])

HABITOS = {
    "agua":      {"columna": "agua_litros",       "unidad": "L",  "label": "Agua"},
    "ejercicio": {"columna": "minutos_ejercicio", "unidad": "min", "label": "Ejercicio"},
    "sueno":     {"columna": "horas_sueno",       "unidad": "h",  "label": "Sueño"},
    "comidas":   {"columna": "comidas_realizadas","unidad": "",   "label": "Comidas"},
}


def _fila_a_dict(r):
    return dict(r) if not isinstance(r, dict) else r


def _metas_activas(id_usuario):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT tipo_meta, valor_objetivo FROM metas WHERE id_usuario = ? AND estado = 'activa'",
        (id_usuario,),
    )
    metas = {r["tipo_meta"]: r["valor_objetivo"] for r in cur.fetchall()}
    conn.close()
    return metas


def _registros_entre(id_usuario, desde, hasta):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """SELECT fecha, agua_litros, comidas_realizadas, horas_sueno, minutos_ejercicio
           FROM registros_diarios
           WHERE id_usuario = ? AND fecha >= ? AND fecha <= ?
           ORDER BY fecha ASC""",
        (id_usuario, desde, hasta),
    )
    filas = [_fila_a_dict(r) for r in cur.fetchall()]
    conn.close()
    return filas


def _score_habito(tipo, valor, metas):
    """Porcentaje de cumplimiento de un hábito contra su meta (capado a 100)."""
    if valor is None:
        return {"valor": None, "meta": metas.get(tipo), "porcentaje": None, "cumplio": False}
    meta = metas.get(tipo)
    if not meta:
        return {"valor": valor, "meta": None, "porcentaje": None, "cumplio": False}
    pct = min(round((valor / meta) * 100, 1), 100.0)
    return {"valor": valor, "meta": meta, "porcentaje": pct, "cumplio": valor >= meta}


def _score_dia(registro, metas):
    if not registro:
        return None
    detalle = {}
    suma, n = 0.0, 0
    for tipo, cfg in HABITOS.items():
        s = _score_habito(tipo, registro.get(cfg["columna"]), metas)
        s["unidad"] = cfg["unidad"]
        detalle[tipo] = s
        if s["porcentaje"] is not None:
            suma += s["porcentaje"]
            n += 1
    general = round(suma / n, 1) if n else None
    return {"fecha": registro["fecha"], "detalle": detalle, "score_general": general}


def _racha_dias(id_usuario, metas, limite=90):
    """Días consecutivos (hacia atrás desde hoy) con score general >= 50%."""
    desde = (date.today() - timedelta(days=limite)).isoformat()
    registros = {r["fecha"]: r for r in _registros_entre(id_usuario, desde, date.today().isoformat())}
    racha = 0
    d = date.today()
    while True:
        reg = registros.get(d.isoformat())
        if reg is None:
            # hoy aún no registra: no corta la racha, se salta al día anterior
            d -= timedelta(days=1)
            reg = registros.get(d.isoformat())
            if reg is None:
                break
        score = _score_dia(reg, metas)
        if score["score_general"] is not None and score["score_general"] >= 50:
            racha += 1
            d -= timedelta(days=1)
        else:
            break
    return racha


# ──────────────────────────────────────────────────────────────
# ENDPOINTS
# ──────────────────────────────────────────────────────────────

@router.get("/diario/{id_usuario}")
def progreso_diario(id_usuario: str, fecha: str | None = None):
    fecha = fecha or date.today().isoformat()
    metas = _metas_activas(id_usuario)
    regs = _registros_entre(id_usuario, fecha, fecha)
    dia = _score_dia(regs[0], metas) if regs else None
    return {
        "fecha": fecha,
        "tiene_registro": dia is not None,
        "dia": dia,
        "metas": metas,
        "racha_dias": _racha_dias(id_usuario, metas),
    }


@router.get("/semanal/{id_usuario}")
def progreso_semanal(id_usuario: str, hasta: str | None = None):
    hasta_d = date.fromisoformat(hasta) if hasta else date.today()
    desde_d = hasta_d - timedelta(days=6)
    metas = _metas_activas(id_usuario)
    regs = {r["fecha"]: r for r in _registros_entre(id_usuario, desde_d.isoformat(), hasta_d.isoformat())}

    dias = []
    for i in range(7):
        f = (desde_d + timedelta(days=i)).isoformat()
        dias.append({"fecha": f, "datos": regs.get(f), "score": _score_dia(regs[f], metas) if f in regs else None})

    con_datos = [d for d in dias if d["score"]]
    scores = [d["score"]["score_general"] for d in con_datos if d["score"]["score_general"] is not None]

    promedios = {}
    for tipo, cfg in HABITOS.items():
        vals = [d["datos"][cfg["columna"]] for d in con_datos if d["datos"].get(cfg["columna"]) is not None]
        promedios[tipo] = round(sum(vals) / len(vals), 2) if vals else None

    tendencia = None
    if len(scores) >= 4:
        mitad = len(scores) // 2
        pri, seg = scores[:mitad], scores[-mitad:]
        m1, m2 = sum(pri) / len(pri), sum(seg) / len(seg)
        tendencia = {"direccion": "subiendo" if m2 > m1 + 3 else "bajando" if m2 < m1 - 3 else "estable",
                     "variacion_pct": round(m2 - m1, 1), "promedio_inicio": round(m1, 1), "promedio_fin": round(m2, 1)}

    return {
        "desde": desde_d.isoformat(),
        "hasta": hasta_d.isoformat(),
        "dias": dias,
        "promedios": promedios,
        "score_semanal": round(sum(scores) / len(scores), 1) if scores else None,
        "tendencia": tendencia,
        "racha_dias": _racha_dias(id_usuario, metas),
        "metas": metas,
    }


@router.get("/mensual/{id_usuario}")
def progreso_mensual(id_usuario: str, mes: str | None = None):
    mes = mes or date.today().strftime("%Y-%m")
    anio, mm = int(mes[:4]), int(mes[5:7])
    import calendar
    ultimo = calendar.monthrange(anio, mm)[1]
    desde, hasta = f"{mes}-01", f"{mes}-{ultimo:02d}"

    metas = _metas_activas(id_usuario)
    regs = {r["fecha"]: r for r in _registros_entre(id_usuario, desde, hasta)}

    series = []
    for d in range(1, ultimo + 1):
        f = f"{mes}-{d:02d}"
        reg = regs.get(f)
        series.append({
            "dia": d,
            "fecha": f,
            "agua": reg["agua_litros"] if reg else None,
            "ejercicio": reg["minutos_ejercicio"] if reg else None,
            "sueno": reg["horas_sueno"] if reg else None,
            "tiene_datos": reg is not None,
        })

    dias_con_datos = [s for s in series if s["tiene_datos"]]
    def _prom(col):
        vals = [s[col] for s in dias_con_datos if s[col] is not None]
        return round(sum(vals) / len(vals), 2) if vals else None

    meta_agua = metas.get("agua")
    dias_cumplio_agua = sum(1 for s in dias_con_datos if meta_agua and s["agua"] is not None and s["agua"] >= meta_agua)

    # comparación con mes anterior
    mes_ant = date(anio, mm, 1) - timedelta(days=1)
    regs_ant = _registros_entre(id_usuario, mes_ant.strftime("%Y-%m-01"), mes_ant.strftime("%Y-%m-%d"))
    vals_ant = [r["agua_litros"] for r in regs_ant if r["agua_litros"] is not None]
    prom_agua_ant = round(sum(vals_ant) / len(vals_ant), 2) if vals_ant else None
    prom_agua = _prom("agua")
    vs_mes_anterior = None
    if prom_agua is not None and prom_agua_ant:
        vs_mes_anterior = {"promedio_mes_anterior": prom_agua_ant,
                           "variacion_pct": round(((prom_agua - prom_agua_ant) / prom_agua_ant) * 100, 1)}

    return {
        "mes": mes,
        "series": series,
        "dias_registrados": len(dias_con_datos),
        "dias_cumplio_meta_agua": dias_cumplio_agua,
        "promedios": {"agua": prom_agua, "ejercicio": _prom("ejercicio"), "sueno": _prom("sueno")},
        "totales": {"agua": round(sum(s["agua"] for s in dias_con_datos if s["agua"] is not None), 2),
                    "ejercicio": sum(s["ejercicio"] for s in dias_con_datos if s["ejercicio"] is not None)},
        "vs_mes_anterior": vs_mes_anterior,
        "metas": metas,
    }
