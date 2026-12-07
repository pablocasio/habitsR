# AgentSync — Esquema completo de la base de datos + prompt para diagramar con IA

Motor: SQLite · Archivo: `backend/app/agentsync.db`
7 tablas, todas las relaciones son 1 usuario → N registros (`usuarios.id_usuario`).

---

## 1. Tabla `usuarios`

| Columna | Tipo | Restricción | Descripción |
|---|---|---|---|
| id_usuario | TEXT | **PK** | Identificador (igual al username) |
| username | TEXT | UNIQUE | Nombre de usuario para login |
| password_hash | TEXT | — | Hash de contraseña |
| nombre | TEXT | NOT NULL | Nombre visible |
| genero | TEXT | — | Género |
| edad | INTEGER | — | Edad |
| rutina | TEXT | — | Nivel de actividad |
| dieta | TEXT | — | Tipo de dieta |
| objetivo | TEXT | — | Objetivo saludable |
| peso | REAL | — | Peso (kg) |
| altura | REAL | — | Altura (m) |
| horas_sueno_objetivo | REAL | DEFAULT 8 | Meta de sueño |
| alergias | TEXT | — | Alergias alimentarias |
| nivel_estres | INTEGER | — | Nivel de estrés |
| horario_ejercicio | TEXT | — | Horario preferido |
| tipo_ejercicio | TEXT | — | Tipo de ejercicio |
| experiencia_ejercicio | TEXT | — | Experiencia |
| comidas_por_dia | INTEGER | DEFAULT 3 | Comidas diarias |
| fecha_registro | TEXT | DEFAULT CURRENT_TIMESTAMP | Alta del usuario |

## 2. Tabla `registros_diarios`

| Columna | Tipo | Restricción | Descripción |
|---|---|---|---|
| id_registro | INTEGER | **PK**, AUTOINCREMENT | ID del registro |
| id_usuario | TEXT | **FK** → usuarios.id_usuario, NOT NULL | Dueño |
| fecha | TEXT | NOT NULL | Día (YYYY-MM-DD) |
| agua_litros | REAL | DEFAULT 0 | Agua bebida |
| comidas_realizadas | INTEGER | DEFAULT 0 | Comidas del día |
| horas_sueno | REAL | — | Horas dormidas |
| minutos_ejercicio | INTEGER | DEFAULT 0 | Minutos de ejercicio |

Restricción extra: `UNIQUE(id_usuario, fecha)` → un registro por usuario/día.

## 3. Tabla `metas`

| Columna | Tipo | Restricción | Descripción |
|---|---|---|---|
| id_meta | INTEGER | **PK**, AUTOINCREMENT | ID de la meta |
| id_usuario | TEXT | **FK** → usuarios.id_usuario, NOT NULL | Dueño |
| tipo_meta | TEXT | NOT NULL | `agua` / `ejercicio` / etc. |
| valor_objetivo | REAL | NOT NULL | Valor a alcanzar |
| estado | TEXT | DEFAULT 'activa' | activa / reemplazada |
| fecha_inicio | TEXT | DEFAULT CURRENT_TIMESTAMP | Inicio |

## 4. Tabla `interacciones_ia`

| Columna | Tipo | Restricción | Descripción |
|---|---|---|---|
| id_interaccion | INTEGER | **PK**, AUTOINCREMENT | ID del mensaje |
| id_usuario | TEXT | **FK** → usuarios.id_usuario, NOT NULL | Dueño |
| rol | TEXT | NOT NULL | user / assistant |
| contenido | TEXT | NOT NULL | Texto del mensaje |
| herramienta_usada | TEXT | — | Tool calling usado |
| timestamp | TEXT | DEFAULT CURRENT_TIMESTAMP | Fecha/hora |

## 5. Tabla `alertas_proactivas`

| Columna | Tipo | Restricción | Descripción |
|---|---|---|---|
| id_alerta | INTEGER | **PK**, AUTOINCREMENT | ID de alerta |
| id_usuario | TEXT | **FK** → usuarios.id_usuario, NOT NULL | Dueño |
| tipo_riesgo | TEXT | NOT NULL | Tipo de riesgo detectado |
| mensaje | TEXT | NOT NULL | Texto de la alerta |
| fecha_generada | TEXT | DEFAULT CURRENT_TIMESTAMP | Generación |
| vista | INTEGER | DEFAULT 0 | 0 = no vista, 1 = vista |

## 6. Tabla `recomendaciones`

| Columna | Tipo | Restricción | Descripción |
|---|---|---|---|
| id_recomendacion | INTEGER | **PK**, AUTOINCREMENT | ID de recomendación |
| id_usuario | TEXT | **FK** → usuarios.id_usuario, NOT NULL | Dueño |
| descripcion | TEXT | NOT NULL | Recomendación |
| tipo_habito | TEXT | NOT NULL | Hábito relacionado |
| fecha_generada | TEXT | DEFAULT CURRENT_TIMESTAMP | Generación |
| estado_aplicacion | TEXT | DEFAULT 'pendiente' | pendiente / aplicada |

## 7. Tabla `comidas_fotos`

| Columna | Tipo | Restricción | Descripción |
|---|---|---|---|
| id_foto | INTEGER | **PK**, AUTOINCREMENT | ID del análisis |
| id_usuario | TEXT | **FK** → usuarios.id_usuario, NOT NULL | Dueño |
| nombre_plato | TEXT | — | Plato detectado |
| tipo_comida | TEXT | — | desayuno / almuerzo / cena |
| calorias_estimadas | REAL | — | kcal |
| proteinas_g | REAL | — | Proteínas |
| carbohidratos_g | REAL | — | Carbohidratos |
| grasas_g | REAL | — | Grasas |
| comentario_metas | TEXT | — | Comparación con metas |
| fecha | TEXT | DEFAULT CURRENT_TIMESTAMP | Fecha de la foto |

---

## 8. Relaciones

| Origen | Cardinalidad | Destino | Descripción |
|---|---|---|---|
| usuarios.id_usuario | 1 → N | registros_diarios.id_usuario | Historial diario |
| usuarios.id_usuario | 1 → N | metas.id_usuario | Metas del usuario |
| usuarios.id_usuario | 1 → N | interacciones_ia.id_usuario | Conversaciones |
| usuarios.id_usuario | 1 → N | alertas_proactivas.id_usuario | Alertas |
| usuarios.id_usuario | 1 → N | recomendaciones.id_usuario | Recomendaciones |
| usuarios.id_usuario | 1 → N | comidas_fotos.id_usuario | Fotos de comidas |

No hay relaciones entre las tablas hijas: todas cuelgan directamente de `usuarios`.

---

## 9. Prompt listo para copiar en una IA

Copia todo el bloque siguiente:

```text
Actúa como diseñador experto de bases de datos. Genera un diagrama
Entidad-Relación (ER) profesional, limpio y legible, en español, a partir
del siguiente esquema SQLite. No inventes tablas, columnas ni relaciones:
usa exactamente lo que se indica.

REGLAS DEL DIAGRAMA:
- Una caja por tabla, con el nombre de la tabla como título en negrita.
- Dentro de cada caja lista solo: columna, tipo y marca PK / FK / UNIQUE.
- Conecta cada tabla hija con "usuarios" mediante una línea 1 → N
  (una cola de "uno" en usuarios y "muchos" en la tabla hija).
- Etiqueta cada relación con una frase corta (ej. "registra", "define").
- Layout jerárquico: "usuarios" arriba al centro; debajo, en una fila,
  registros_diarios, metas, interacciones_ia, alertas_proactivas,
  recomendaciones y comidas_fotos.
- Estilo académico minimalista: fondo blanco, cajas con borde redondeado,
  encabezado de color distinto, texto oscuro, sin sombras ni degradados.
- Fuente sans-serif legible. Debe verse bien en una hoja A4 horizontal.
- Incluye una leyenda: PK = Primary Key, FK = Foreign Key, UK = Unique.

ESQUEMA:

usuarios (PK id_usuario TEXT, username TEXT UK, password_hash TEXT,
nombre TEXT NOT NULL, genero TEXT, edad INTEGER, rutina TEXT, dieta TEXT,
objetivo TEXT, peso REAL, altura REAL, horas_sueno_objetivo REAL DEFAULT 8,
alergias TEXT, nivel_estres INTEGER, horario_ejercicio TEXT,
tipo_ejercicio TEXT, experiencia_ejercicio TEXT,
comidas_por_dia INTEGER DEFAULT 3, fecha_registro TEXT)

registros_diarios (PK id_registro INTEGER, FK id_usuario TEXT NOT NULL,
fecha TEXT NOT NULL, agua_litros REAL DEFAULT 0,
comidas_realizadas INTEGER DEFAULT 0, horas_sueno REAL,
minutos_ejercicio INTEGER DEFAULT 0,
UNIQUE(id_usuario, fecha))

metas (PK id_meta INTEGER, FK id_usuario TEXT NOT NULL,
tipo_meta TEXT NOT NULL, valor_objetivo REAL NOT NULL,
estado TEXT DEFAULT 'activa', fecha_inicio TEXT)

interacciones_ia (PK id_interaccion INTEGER, FK id_usuario TEXT NOT NULL,
rol TEXT NOT NULL, contenido TEXT NOT NULL, herramienta_usada TEXT,
timestamp TEXT)

alertas_proactivas (PK id_alerta INTEGER, FK id_usuario TEXT NOT NULL,
tipo_riesgo TEXT NOT NULL, mensaje TEXT NOT NULL,
fecha_generada TEXT, vista INTEGER DEFAULT 0)

recomendaciones (PK id_recomendacion INTEGER, FK id_usuario TEXT NOT NULL,
descripcion TEXT NOT NULL, tipo_habito TEXT NOT NULL,
fecha_generada TEXT, estado_aplicacion TEXT DEFAULT 'pendiente')

comidas_fotos (PK id_foto INTEGER, FK id_usuario TEXT NOT NULL,
nombre_plato TEXT, tipo_comida TEXT, calorias_estimadas REAL,
proteinas_g REAL, carbohidratos_g REAL, grasas_g REAL,
comentario_metas TEXT, fecha TEXT)

RELACIONES (todas 1 → N desde usuarios):
usuarios.id_usuario → registros_diarios.id_usuario  ("registra sus días")
usuarios.id_usuario → metas.id_usuario               ("define")
usuarios.id_usuario → interacciones_ia.id_usuario    ("conversa")
usuarios.id_usuario → alertas_proactivas.id_usuario  ("recibe")
usuarios.id_usuario → recomendaciones.id_usuario     ("recibe")
usuarios.id_usuario → comidas_fotos.id_usuario       ("registra")

Entrega la imagen en alta resolución (PNG o SVG), sin texto cortado y sin
marcadores de agua.
```

Si la IA solo devuelve texto, pídele además:

```text
Ahora entrega el mismo diagrama en código Mermaid (erDiagram) válido.
```

---

## 10. Alternativa: DBML para dbdiagram.io

Pega esto en https://dbdiagram.io para obtener el diagrama editable:

```dbml
Table usuarios {
  id_usuario text [pk]
  username text [unique]
  password_hash text
  nombre text [not null]
  genero text
  edad integer
  rutina text
  dieta text
  objetivo text
  peso real
  altura real
  horas_sueno_objetivo real [default: 8]
  alergias text
  nivel_estres integer
  horario_ejercicio text
  tipo_ejercicio text
  experiencia_ejercicio text
  comidas_por_dia integer [default: 3]
  fecha_registro text
}

Table registros_diarios {
  id_registro integer [pk, increment]
  id_usuario text [not null, ref: > usuarios.id_usuario]
  fecha text [not null]
  agua_litros real [default: 0]
  comidas_realizadas integer [default: 0]
  horas_sueno real
  minutos_ejercicio integer [default: 0]
  indexes {
    (id_usuario, fecha) [unique]
  }
}

Table metas {
  id_meta integer [pk, increment]
  id_usuario text [not null, ref: > usuarios.id_usuario]
  tipo_meta text [not null]
  valor_objetivo real [not null]
  estado text [default: 'activa']
  fecha_inicio text
}

Table interacciones_ia {
  id_interaccion integer [pk, increment]
  id_usuario text [not null, ref: > usuarios.id_usuario]
  rol text [not null]
  contenido text [not null]
  herramienta_usada text
  timestamp text
}

Table alertas_proactivas {
  id_alerta integer [pk, increment]
  id_usuario text [not null, ref: > usuarios.id_usuario]
  tipo_riesgo text [not null]
  mensaje text [not null]
  fecha_generada text
  vista integer [default: 0]
}

Table recomendaciones {
  id_recomendacion integer [pk, increment]
  id_usuario text [not null, ref: > usuarios.id_usuario]
  descripcion text [not null]
  tipo_habito text [not null]
  fecha_generada text
  estado_aplicacion text [default: 'pendiente']
}

Table comidas_fotos {
  id_foto integer [pk, increment]
  id_usuario text [not null, ref: > usuarios.id_usuario]
  nombre_plato text
  tipo_comida text
  calorias_estimadas real
  proteinas_g real
  carbohidratos_g real
  grasas_g real
  comentario_metas text
  fecha text
}
```
