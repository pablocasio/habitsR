"""
seed_semana.py — Deja la semana actual visible en el dashboard.

Carga registros desde hoy-6 hasta hoy (la misma ventana de 7 días que usa
la API) y hace que el registro de HOY alcance exactamente las metas activas,
para que los cuatro círculos del módulo "Hoy" se vean completos.

- 'pablo' (usuario con el que se entra en la app): semana completa.
- 'demo-pablo': solo se rellena hoy, para no borrar el bajón del patrón
  que usa la demo de proactividad.

Es idempotente: usa UPSERT, podés correrlo las veces que quieras.

Uso (desde backend/):
    venv/bin/python seed_semana.py
"""

from datetime import date, timedelta

from app.database import get_connection

# Factores aplicados a las metas de los 6 días anteriores (de más viejo a ayer)
FACTORES_SEMANA = [0.80, 0.90, 0.70, 0.85, 0.95, 1.00]

CONFIG = {
    "pablo": {"semana_completa": True},
    "demo-pablo": {"semana_completa": False},  # preserva el patrón de la demo
}


def metas_del_usuario(cur, id_usuario):
    """Metas activas; si el usuario demo no tiene meta de sueño/comidas,
    se toman del perfil o se usa un default razonable."""
    cur.execute(
        "SELECT tipo_meta, valor_objetivo FROM metas WHERE id_usuario = ? AND estado = 'activa'",
        (id_usuario,),
    )
    metas = {r[0]: r[1] for r in cur.fetchall()}
    cur.execute(
        "SELECT horas_sueno_objetivo, comidas_por_dia FROM usuarios WHERE id_usuario = ?",
        (id_usuario,),
    )
    perfil = cur.fetchone() or (8, 4)
    metas.setdefault("sueno", perfil[0] or 8)
    metas.setdefault("comidas", perfil[1] or 4)
    metas.setdefault("agua", 2.5)
    metas.setdefault("ejercicio", 30)
    return metas


def valores_para(metas, factor):
    def redondear(valor, entero=False):
        return int(round(valor)) if entero else round(valor, 2)

    return {
        "agua_litros": redondear(metas["agua"] * factor),
        "minutos_ejercicio": redondear(metas["ejercicio"] * factor, entero=True),
        "horas_sueno": redondear(metas["sueno"] * factor),
        "comidas_realizadas": redondear(metas["comidas"] * factor, entero=True),
    }


def main():
    hoy = date.today()
    conn = get_connection()
    cur = conn.cursor()

    for id_usuario, cfg in CONFIG.items():
        metas = metas_del_usuario(cur, id_usuario)
        dias = range(6, -1, -1) if cfg["semana_completa"] else [0]

        n_dias = len(dias)
        for dias_atras in dias:
            fecha = (hoy - timedelta(days=dias_atras)).isoformat()
            # Hoy siempre al 100%: los círculos del módulo "Hoy" se ven llenos
            factor = 1.0 if dias_atras == 0 else FACTORES_SEMANA[6 - dias_atras]
            v = valores_para(metas, factor)
            cur.execute(
                """INSERT INTO registros_diarios
                   (id_usuario, fecha, agua_litros, minutos_ejercicio, horas_sueno, comidas_realizadas)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id_usuario, fecha) DO UPDATE SET
                       agua_litros=excluded.agua_litros,
                       minutos_ejercicio=excluded.minutos_ejercicio,
                       horas_sueno=excluded.horas_sueno,
                       comidas_realizadas=excluded.comidas_realizadas""",
                (id_usuario, fecha, v["agua_litros"], v["minutos_ejercicio"],
                 v["horas_sueno"], v["comidas_realizadas"]),
            )

        print(f"{id_usuario}: {n_dias} día(s) cargado(s) hasta {hoy} — hoy al 100% de {metas}")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    main()
