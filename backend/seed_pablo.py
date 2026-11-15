"""
seed_pablo.py — Caso de demostración personalizado: Pablo Albino Casio.

Perfil: 65 kg, ejercicio constante.
Caso real: hace ejercicio a diario pero descuida la hidratación.
El sistema detecta el riesgo de deshidratación por actividad física,
genera una alerta proactiva, y Pablo mejora hasta su meta de 3 litros.

Meta de agua calculada con fórmula estándar:
  35 ml x 65 kg = 2.275 L (base) + 0.7 L (ejercicio diario) ≈ 3.0 L

Uso (desde la carpeta backend/, con el venv activado):
    cd ~/Downloads/agentsync-frontend/agentsync-frontend/backend
    source venv/bin/activate
    python seed_pablo.py

Idempotente: se puede correr varias veces sin duplicados.
"""

from datetime import date, timedelta

from app.database import get_connection  # MISMA conexión/BD que usa la app

ID_USUARIO = "pablo"          # tu usuario real en la app
HOY = date.today()

conn = get_connection()
cur = conn.cursor()

# ──────────────────────────────────────────────────────────────
# 1. USUARIO — actualiza el perfil existente de Pablo
# ──────────────────────────────────────────────────────────────
cur.execute(
    """INSERT INTO usuarios
       (id_usuario, username, password_hash, nombre, genero, edad,
        rutina, dieta, objetivo, peso, altura, horas_sueno_objetivo,
        alergias, nivel_estres, horario_ejercicio)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
       ON CONFLICT(id_usuario) DO UPDATE SET
           nombre=excluded.nombre, rutina=excluded.rutina,
           dieta=excluded.dieta, objetivo=excluded.objetivo,
           peso=excluded.peso, alergias=excluded.alergias,
           horario_ejercicio=excluded.horario_ejercicio""",
    (
        ID_USUARIO, "pablo", None,
        "Pablo Albino Casio", "Masculino", None,
        "Activa (ejercicio diario)",
        "Omnívora",
        "Mejorar hidratación para sostener mi rendimiento en el ejercicio",
        65.0, None, 8.0,
        "Ninguna", 5, "Mañanas y tardes",
    ),
)

# ──────────────────────────────────────────────────────────────
# 2. METAS — meta de agua calculada por peso + ejercicio
# ──────────────────────────────────────────────────────────────
cur.execute("UPDATE metas SET estado = 'reemplazada' WHERE id_usuario = ? AND estado = 'activa'", (ID_USUARIO,))
metas = [
    ("agua", 3.0),       # 35ml x 65kg = 2.275L + 0.7L ejercicio ≈ 3L
    ("ejercicio", 60.0),
    ("sueno", 8.0),
    ("comidas", 4.0),
]
for tipo, valor in metas:
    cur.execute(
        """INSERT INTO metas (id_usuario, tipo_meta, valor_objetivo, estado, fecha_inicio)
           VALUES (?, ?, ?, 'activa', ?)""",
        (ID_USUARIO, tipo, valor, (HOY - timedelta(days=7)).isoformat()),
    )

# ──────────────────────────────────────────────────────────────
# 3. REGISTROS DIARIOS — ejercicio constante, agua descuidada → mejora
#    Días 1-3: ejercicio sí, agua no  | Días 4-7: hidratación al meta
# ──────────────────────────────────────────────────────────────
registros = [
    # (días_atrás, agua, comidas, sueño, ejercicio)
    (7, 1.0, 3, 6.5, 45),
    (6, 1.2, 3, 7.0, 50),
    (5, 0.9, 2, 6.0, 40),
    (4, 1.8, 3, 6.5, 45),
    (3, 2.2, 4, 7.0, 50),
    (2, 2.7, 4, 7.5, 55),
    (1, 3.0, 4, 7.5, 60),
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
# 4. ALERTA PROACTIVA — deshidratación por ejercicio constante
# ──────────────────────────────────────────────────────────────
cur.execute(
    """INSERT INTO alertas_proactivas (id_usuario, tipo_riesgo, mensaje, fecha_generada, vista)
       SELECT ?, ?, ?, ?, 1
       WHERE NOT EXISTS (
           SELECT 1 FROM alertas_proactivas
           WHERE id_usuario = ? AND tipo_riesgo = ? AND vista = 1
       )""",
    (
        ID_USUARIO, "deshidratacion_por_ejercicio",
        "Entrenas todos los días (40-50 min) pero tomas menos de 1.2 litros de agua. "
        "Con tu nivel de actividad necesitas mínimo 3 litros: corres riesgo de "
        "cólicos, fatiga y bajo rendimiento.",
        (HOY - timedelta(days=4)).isoformat(),
        ID_USUARIO, "deshidratacion_por_ejercicio",
    ),
)

# ──────────────────────────────────────────────────────────────
# 5. RECOMENDACIONES — el plan que siguió Pablo
# ──────────────────────────────────────────────────────────────
cur.execute("DELETE FROM recomendaciones WHERE id_usuario = ?", (ID_USUARIO,))
recs = [
    ("Toma 500 ml de agua apenas despiertes, antes de entrenar.", "agua", "aplicada",
     (HOY - timedelta(days=4)).isoformat()),
    ("Hidrátate durante el ejercicio: 250 ml cada 20 minutos de entrenamiento.", "agua", "aplicada",
     (HOY - timedelta(days=3)).isoformat()),
    ("Lleva una botella de 1 litro al trabajo y termínala antes de volver.", "agua", "aplicada",
     (HOY - timedelta(days=2)).isoformat()),
    ("Mantén los 3 litros diarios; tu rendimiento depende de la hidratación, no solo del entrenamiento.", "agua", "pendiente",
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
# 6. COMIDAS CON FOTO — alimentación de alguien que entrena
# ──────────────────────────────────────────────────────────────
cur.execute("DELETE FROM comidas_fotos WHERE id_usuario = ?", (ID_USUARIO,))
comidas = [
    ("Huevos revueltos con avena", "desayuno", 420, 24, 45, 16, "Buena proteína pre-entrenamiento"),
    ("Pechuga de pollo con arroz y brócoli", "almuerzo", 580, 42, 65, 14, "Ideal para recuperación muscular"),
    ("Batido de proteína con plátano", "post-entreno", 310, 28, 38, 5, "Perfecto después de tu sesión"),
    ("Ensalada de atún con aguacate", "cena", 390, 26, 18, 22, "Cena completa, buenas grasas"),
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
# 7. INTERACCIONES CON LA IA — la conversación del caso
# ──────────────────────────────────────────────────────────────
cur.execute("DELETE FROM interacciones_ia WHERE id_usuario = ?", (ID_USUARIO,))
chat = [
    ("user", "Hola, últimamente me siento cansado en los entrenamientos a pesar de que duermo bien", None, 5),
    ("assistant", "Pablo, revisé tu historial: entrenas 40-50 minutos diarios pero tomas menos de "
                  "1.2 litros de agua. Para tu peso (65 kg) y tu actividad necesitas mínimo 3 litros. "
                  "La fatiga que sientes es deshidratación, no falta de descanso.", "consultar_historial", 5),
    ("user", "No sabía eso, ¿me pones una meta de 3 litros de agua?", None, 4),
    ("assistant", "Listo Pablo, tu meta quedó en 3 litros. Recuerda: 35 ml por cada kilo de tu peso, "
                  "más un extra por el ejercicio diario. Empieza mañana con 500 ml apenas despiertes.", "guardar_meta", 4),
    ("user", "¿Cómo voy con el agua?", None, 1),
    ("assistant", "Pablo, excelente noticia: hoy llegaste a 3 litros y cumpliste tu meta. Vienes subiendo "
                  "desde 0.9 litros hace 4 días, y tu ejercicio también subió a 60 minutos. La hidratación "
                  "ya está a la altura de tu entrenamiento. Así se hace.", "analizar_patron_cumplimiento", 1),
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

print("=" * 60)
print("Caso de Pablo Albino Casio cargado correctamente")
print("=" * 60)
print(f"Usuario        : pablo (Pablo Albino Casio, 65 kg)")
print(f"Registros      : {n_reg} días de historial")
print(f"Recomendaciones: {n_rec}")
print(f"Chat IA        : {n_chat} mensajes")
print()
print("CASO: ejercicio constante pero agua descuidada (1.0L)")
print("  -> alerta proactiva de deshidratación -> mejora hasta 3.0L")
print()
print("Meta de agua: 35ml x 65kg = 2.275L + ejercicio ≈ 3.0 litros")
print()
print("En la app: preguntale al chat '¿Cómo voy con el agua?'")
