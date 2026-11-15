"""
seed_demo.py — Carga de datos de demostración para AgentSync.

Crea el usuario 'demo-mejoria' con 7 días de historial realista:
  Días 1-3: malos hábitos (poca agua, mal sueño, cero ejercicio)
  Día 3:    el sistema genera una ALERTA PROACTIVA
  Días 4-7: mejora progresiva (caso de mejora verificable)

Uso (desde la carpeta backend/, con el venv activado):
    cd ~/Downloads/agentsync-frontend/agentsync-frontend/backend
    source venv/bin/activate
    python seed_demo.py

El script es idempotente: si ya corriste, lo vuelves a correr
sin duplicados (usa INSERT OR IGNORE / reemplaza registros diarios).
"""

from datetime import date, timedelta

from app.database import get_connection  # usa la MISMA conexión/BD de la app

ID_USUARIO = "demo-mejoria"
HOY = date.today()

# ──────────────────────────────────────────────────────────────
# 1. USUARIO
# ──────────────────────────────────────────────────────────────
conn = get_connection()
cur = conn.cursor()

cur.execute(
    """INSERT OR IGNORE INTO usuarios
       (id_usuario, username, password_hash, nombre, genero, edad,
        rutina, dieta, objetivo, peso, altura, horas_sueno_objetivo,
        alergias, nivel_estres, horario_ejercicio)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
    (
        ID_USUARIO, "demo-mejoria", None,
        "María Torres", "Femenino", 28,
        "Sedentaria (oficina)",
        "Omnívora con poca verdura",
        "Mejorar hidratación y empezar a hacer ejercicio",
        68.5, 162.0, 8.0,
        "Ninguna", 7, "Tardes (después del trabajo)",
    ),
)

# ──────────────────────────────────────────────────────────────
# 2. METAS (una por hábito, todas activas)
# ──────────────────────────────────────────────────────────────
metas = [
    ("agua", 3.0),
    ("ejercicio", 45.0),
    ("sueno", 8.0),
    ("comidas", 4.0),
]
cur.execute("UPDATE metas SET estado = 'reemplazada' WHERE id_usuario = ? AND estado = 'activa'", (ID_USUARIO,))
for tipo, valor in metas:
    cur.execute(
        """INSERT INTO metas (id_usuario, tipo_meta, valor_objetivo, estado, fecha_inicio)
           VALUES (?, ?, ?, 'activa', ?)""",
        (ID_USUARIO, tipo, valor, (HOY - timedelta(days=7)).isoformat()),
    )

# ──────────────────────────────────────────────────────────────
# 3. REGISTROS DIARIOS — la historia de mejora
#    Días 1-3 caída | Día 4 punto de inflexión | Días 5-7 mejora
# ──────────────────────────────────────────────────────────────
registros = [
    # (días_atrás, agua, comidas, sueño, ejercicio)
    (7, 0.8, 2, 5.0, 0),
    (6, 1.0, 2, 5.5, 0),
    (5, 0.9, 3, 5.0, 0),
    (4, 1.5, 3, 6.0, 15),
    (3, 2.0, 4, 6.5, 25),
    (2, 2.6, 4, 7.0, 35),
    (1, 3.0, 4, 7.5, 45),
]
for dias_atras, agua, comidas, sueno, ejercicio in registros:
    fecha = (HOY - timedelta(days=dias_atras)).isoformat()
    cur.execute(
        """INSERT INTO registros_diarios
           (id_usuario, fecha, agua_litros, comidas_realizadas, horas_sueno, minutos_ejercicio)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(id_usuario, fecha)
           DO UPDATE SET agua_litros=excluded.agua_litros,
                         comidas_realizadas=excluded.comidas_realizadas,
                         horas_sueno=excluded.horas_sueno,
                         minutos_ejercicio=excluded.minutos_ejercicio""",
        (ID_USUARIO, fecha, agua, comidas, sueno, ejercicio),
    )

# ──────────────────────────────────────────────────────────────
# 4. ALERTA PROACTIVA (generada el día 4, ya vista)
# ──────────────────────────────────────────────────────────────
cur.execute(
    """INSERT INTO alertas_proactivas (id_usuario, tipo_riesgo, mensaje, fecha_generada, vista)
       SELECT ?, ?, ?, ?, 1
       WHERE NOT EXISTS (
           SELECT 1 FROM alertas_proactivas
           WHERE id_usuario = ? AND tipo_riesgo = ? AND vista = 1
       )""",
    (
        ID_USUARIO, "caida_hidratacion_y_sueno",
        "Detectamos 3 días consecutivos con menos de 1 litro de agua y menos de 6 horas de sueño. "
        "Tu cuerpo necesita hidratarse y descansar para sostener cualquier cambio de hábito.",
        (HOY - timedelta(days=4)).isoformat(),
        ID_USUARIO, "caida_hidratacion_y_sueno",
    ),
)

# ──────────────────────────────────────────────────────────────
# 5. RECOMENDACIONES (una por fase del caso)
# ──────────────────────────────────────────────────────────────
cur.execute("DELETE FROM recomendaciones WHERE id_usuario = ?", (ID_USUARIO,))
recs = [
    ("Empieza con un vaso de agua grande apenas despiertes, antes del celular.", "agua", "aplicada",
     (HOY - timedelta(days=4)).isoformat()),
    ("Camina 15 minutos en tu hora de almuerzo; no necesitas gimnasio todavía.", "ejercicio", "aplicada",
     (HOY - timedelta(days=4)).isoformat()),
    ("Acuéstate 30 minutos antes esta semana; apaga pantallas 20 min antes.", "sueno", "aplicada",
     (HOY - timedelta(days=3)).isoformat()),
    ("Mantén el ritmo: tu agua ya llegó a 3L. Ahora cuida que no caiga el fin de semana.", "agua", "pendiente",
     (HOY - timedelta(days=1)).isoformat()),
]
for desc, tipo, estado, fecha in recs:
    cur.execute(
        """INSERT INTO recomendaciones
           (id_usuario, descripcion, tipo_habito, fecha_generada, estado_aplicacion)
           VALUES (?, ?, ?, ?, ?)""",
        (ID_USUARIO, desc, tipo, fecha, estado),
    )

# ──────────────────────────────────────────────────────────────
# 6. COMIDAS CON FOTO (módulo nutrición, 4 días de ejemplo)
# ──────────────────────────────────────────────────────────────
cur.execute("DELETE FROM comidas_fotos WHERE id_usuario = ?", (ID_USUARIO,))
comidas = [
    ("Avena con plátano", "desayuno", 320, 10, 55, 8, "Bien para empezar el día"),
    ("Pollo con arroz y ensalada", "almuerzo", 550, 38, 60, 15, "Buena proteína, porción adecuada"),
    ("Sandwich de atún", "cena", 380, 22, 40, 14, "Cena ligera, bien"),
    ("Yogur con frutos rojos", "snack", 180, 12, 22, 5, "Snack saludable, buena elección"),
]
for i, (plato, tipo, cal, prot, carb, grasa, comentario) in enumerate(comidas):
    cur.execute(
        """INSERT INTO comidas_fotos
           (id_usuario, nombre_plato, tipo_comida, calorias_estimadas,
            proteinas_g, carbohidratos_g, grasas_g, comentario_metas, fecha)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (ID_USUARIO, plato, tipo, cal, prot, carb, grasa, comentario,
         (HOY - timedelta(days=3 - i)).isoformat()),
    )

# ──────────────────────────────────────────────────────────────
# 7. INTERACCIONES CON LA IA (la conversación del caso)
# ──────────────────────────────────────────────────────────────
cur.execute("DELETE FROM interacciones_ia WHERE id_usuario = ?", (ID_USUARIO,))
chat = [
    ("user", "Hola, la verdad esta semana me siento sin energía", None, 5),
    ("assistant", "María, revisé tus últimos 3 días y veo menos de 1 litro de agua y alrededor de 5 horas de sueño. "
                  "Con eso cualquiera se siente sin energía. ¿Te parece si atacamos primero el agua?", "consultar_historial", 5),
    ("user", "Sí, quiero tomar 3 litros de agua al día", None, 4),
    ("assistant", "Listo, guardé tu meta de 3 litros. Mañana empieza con un vaso grande apenas despiertes, "
                  "antes de agarrar el celular.", "guardar_meta", 4),
    ("user", "¿Cómo voy con el agua?", None, 1),
    ("assistant", "María, vas increíble: llevas 3 litros hoy, ya cumpliste tu meta. Y tu sueño subió de 5 a 7.5 horas "
                  "desde el lunes. Lo que estás haciendo está funcionando, no lo sueltes.", "analizar_patron_cumplimiento", 1),
]
for rol, contenido, herramienta, dias_atras in chat:
    cur.execute(
        """INSERT INTO interacciones_ia (id_usuario, rol, contenido, herramienta_usada, timestamp)
           VALUES (?, ?, ?, ?, ?)""",
        (ID_USUARIO, rol, contenido, herramienta,
         f"{(HOY - timedelta(days=dias_atras)).isoformat()} 20:00:00"),
    )

conn.commit()

# ──────────────────────────────────────────────────────────────
# RESUMEN
# ──────────────────────────────────────────────────────────────
cur.execute("SELECT COUNT(*) FROM registros_diarios WHERE id_usuario = ?", (ID_USUARIO,))
n_reg = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM recomendaciones WHERE id_usuario = ?", (ID_USUARIO,))
n_rec = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM interacciones_ia WHERE id_usuario = ?", (ID_USUARIO,))
n_chat = cur.fetchone()[0]
conn.close()

print("=" * 55)
print("Datos de demostración cargados correctamente")
print("=" * 55)
print(f"Usuario        : demo-mejoria (María Torres, 28 años)")
print(f"Registros      : {n_reg} días (de caída a mejora)")
print(f"Recomendaciones: {n_rec}")
print(f"Chat IA        : {n_chat} mensajes")
print()
print("CASO DE MEJORA: agua 0.8L → 3.0L | sueño 5h → 7.5h | ejercicio 0 → 45 min")
print()
print("Para verlo en la app: iniciá sesión como 'demo-mejoria' y preguntale")
print("al chat: '¿Cómo voy esta semana?' — el agente detectará la tendencia.")
