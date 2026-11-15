"""
personalidad.py — La voz de AgentSync en alertas, recomendaciones y nutrición.

Un solo lugar donde vive el tono del sistema: cálido, cercano, con humor liviano,
que cita los datos reales del usuario en vez de dar consejos genéricos.

Uso:
    from personalidad import mensaje_alerta, mensaje_recomendacion, comentario_nutricion

    mensaje_alerta("caida_hidratacion", nombre="Pablo", dato="3 días", nivel="leve")
    mensaje_recomendacion("agua", nombre="Pablo", dato="0.9L el miércoles", meta="3L")
    comentario_nutricion("Batido de proteína", "post-entreno", proteinas=28, calorias=310, nombre="Pablo")
"""

# ──────────────────────────────────────────────────────────────
# 1. ALERTAS — dos niveles: leve (observación amable) y moderado (directo, con datos)
#    {nombre} = nombre del usuario, {dato} = el dato concreto detectado
# ──────────────────────────────────────────────────────────────

PLANTILLAS_ALERTA = {
    "caida_hidratacion": (
        "Che {nombre}, noté que el agua bajó {dato}. ¿Todo bien? A veces con el ritmo se nos pasa — ¿empezamos hoy con un vaso grande apenas despiertes?",
        "{nombre}, van {dato} con menos agua de lo que tu cuerpo pide. No es regaño: es que ya te conozco y sé que puedes mantenerlo. Hoy vale, ¿no?",
    ),
    "deshidratacion_por_ejercicio": (
        "Ojo con esto {nombre}: entrenas a diario pero el agua no te acompaña ({dato}). Tu rendimiento depende tanto del agua como del entrenamiento.",
        "{nombre}, {dato} de ejercicio con esa hidratación es pedirle demasiado al cuerpo. Cólicos y fatiga no son falta de voluntad: es que te falta agua. ¿Lo arreglamos?",
    ),
    "caida_sueno": (
        "{nombre}, vi que el sueño anda corto ({dato}). Todo lo demás cuesta el doble cuando no descansas. ¿Qué tal apagar pantallas 20 min antes hoy?",
        "{nombre}, {dato} durmiendo poco no es sostenible, y lo sabes. No te pido 8 horas hoy: pido que mañana duermas 30 minutos más que ayer. ¿Trato?",
    ),
    "falta_ejercicio": (
        "¿Qué pasó {nombre}? El ejercicio desapareció {dato}. No pasa nada — a veces la semana se traga todo. ¿Retomamos con algo suave mañana?",
        "{nombre}, llevas {dato} sin moverte y sé que no eres de quedarse quieto. No necesitas la sesión perfecta: 15 minutos cuentan. ¿Hoy?",
    ),
    "baja_comidas": (
        "{nombre}, tus comidas bajaron a {dato}. ¿Estás comiendo bien o andas a las carreras? Tu cuerpo necesita combustible, no solo café.",
        "{nombre}, {dato} comidas al día con tu nivel de actividad no alcanza. No es por molestar: es que sin comida no hay energía ni para el chat conmigo.",
    ),
}

_ALERTA_DEFAULT = (
    "¿Cómo andas {nombre}? Detecté algo en tus hábitos ({dato}) que vale la pena mirar. Cuando puedas, echale un ojo.",
    "{nombre}, estuve revisando tus datos y hay algo que me preocupa un poco: {dato}. ¿Lo vemos juntos?",
)


def mensaje_alerta(tipo_riesgo: str, nombre: str = "amigo", dato: str = "", nivel: str = "leve") -> str:
    """
    Devuelve el mensaje de alerta con el tono pedido.
    nivel: "leve" (observación amable) | "moderado" (directo, con datos).
    Cualquier otro valor cae a "leve".
    """
    plantillas = PLANTILLAS_ALERTA.get(tipo_riesgo, _ALERTA_DEFAULT)
    idx = 1 if nivel == "moderado" else 0
    return plantillas[idx].format(nombre=nombre, dato=dato)


# ──────────────────────────────────────────────────────────────
# 2. RECOMENDACIONES — citan el dato concreto del usuario, no consejos genéricos
# ──────────────────────────────────────────────────────────────

def mensaje_recomendacion(habito: str, nombre: str = "amigo", dato: str = "", meta: str = "") -> str:
    """Un consejo escrito a la medida, citando el dato que lo motivó."""
    recs = {
        "agua": (
            "{nombre}, vi {dato}. Tú entrenas en las mañanas: 500 ml apenas despiertas y 250 más en el calentamiento. "
            "Así llegas al ejercicio hidratado, no reconstruyéndote a la mitad. Tu meta: {meta}."
        ),
        "ejercicio": (
            "{nombre}, noté {dato}. No necesitas la sesión perfecta: 15 minutos de caminata rápida cuentan igual. "
            "El hábito se construye con constancia, no con héroes de un día."
        ),
        "sueno": (
            "{nombre}, revisé {dato}. No te pido dormir temprano de golpe: acuéstate solo 30 minutos antes que ayer "
            "y apaga pantallas 20 min antes. Tu cuerpo hace el resto."
        ),
        "comidas": (
            "{nombre}, vi {dato}. Lleva algo a la oficina que no dependa de la voluntad de las 2 pm: fruta, yogur, "
            "unos frutos secos. Cuando el hambre decide por ti, pierdes."
        ),
    }
    plantilla = recs.get(habito, "{nombre}, vi {dato}. ¿Le damos una vuelta a esto juntos?")
    return plantilla.format(nombre=nombre, dato=dato, meta=meta)


# ──────────────────────────────────────────────────────────────
# 3. NUTRICIÓN — la nutricionista sin lupa: comenta con cariño y criterio
# ──────────────────────────────────────────────────────────────

def comentario_nutricion(nombre_plato: str, tipo_comida: str,
                         proteinas: float | None = None,
                         calorias: float | None = None,
                         nombre: str = "amigo") -> str:
    """Comentario corto y cálido sobre un plato registrado con foto."""
    base = f'{nombre}, "{nombre_plato}"'
    if tipo_comida == "post-entreno":
        if proteinas and proteinas >= 20:
            return f"{base}: proteína completa justo después de entrenar. Esto es exactamente lo que tu cuerpo pedía. Punto perfecto."
        return f"{base}: bien pensado para después del ejercicio. Le sumaría un poco más de proteína la próxima."
    if tipo_comida == "desayuno":
        if calorias and calorias > 400:
            return f"{base}: desayuno completo para arrancar con todo. Así se empieza el día, con combustible real."
        return f"{base}: ligero pero decente. Si entrenas en las mañanas, considera sumarle algo de proteína."
    if tipo_comida == "cena":
        return f"{base}: cena bien armada, completa sin ser pesada. Descansa tranquilo."
    if proteinas and proteinas >= 25:
        return f"{base}: buena fuente de proteína ({int(proteinas)} g). Tu músculo te lo agradece."
    return f"{base}: buena elección. Pequeños detalles así son los que sostienen el hábito."
