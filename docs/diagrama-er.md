# Diagrama Entidad-Relación — AgentSync

Base de datos SQLite: `backend/app/agentsync.db`

Todas las tablas hijas apuntan a `usuarios.id_usuario` (relación 1 → N).

```mermaid
erDiagram
    usuarios ||--o{ registros_diarios : "registra sus días"
    usuarios ||--o{ metas : "define"
    usuarios ||--o{ interacciones_ia : "conversa"
    usuarios ||--o{ alertas_proactivas : "recibe"
    usuarios ||--o{ recomendaciones : "recibe"
    usuarios ||--o{ comidas_fotos : "registra"

    usuarios {
        TEXT id_usuario PK
        TEXT username UK
        TEXT password_hash
        TEXT nombre
        TEXT genero
        INTEGER edad
        TEXT rutina
        TEXT dieta
        TEXT objetivo
        REAL peso
        REAL altura
        REAL horas_sueno_objetivo
        TEXT alergias
        INTEGER nivel_estres
        TEXT horario_ejercicio
        TEXT tipo_ejercicio
        TEXT experiencia_ejercicio
        INTEGER comidas_por_dia
        TEXT fecha_registro
    }

    registros_diarios {
        INTEGER id_registro PK
        TEXT id_usuario FK
        TEXT fecha
        REAL agua_litros
        INTEGER comidas_realizadas
        REAL horas_sueno
        INTEGER minutos_ejercicio
    }

    metas {
        INTEGER id_meta PK
        TEXT id_usuario FK
        TEXT tipo_meta
        REAL valor_objetivo
        TEXT estado
        TEXT fecha_inicio
    }

    interacciones_ia {
        INTEGER id_interaccion PK
        TEXT id_usuario FK
        TEXT rol
        TEXT contenido
        TEXT herramienta_usada
        TEXT timestamp
    }

    alertas_proactivas {
        INTEGER id_alerta PK
        TEXT id_usuario FK
        TEXT tipo_riesgo
        TEXT mensaje
        TEXT fecha_generada
        INTEGER vista
    }

    recomendaciones {
        INTEGER id_recomendacion PK
        TEXT id_usuario FK
        TEXT descripcion
        TEXT tipo_habito
        TEXT fecha_generada
        TEXT estado_aplicacion
    }

    comidas_fotos {
        INTEGER id_foto PK
        TEXT id_usuario FK
        TEXT nombre_plato
        TEXT tipo_comida
        REAL calorias_estimadas
        REAL proteinas_g
        REAL carbohidratos_g
        REAL grasas_g
        TEXT comentario_metas
        TEXT fecha
    }
```

## Cómo visualizarlo

### Opción 1: VS Code (sin instalar nada más)

1. Abre este archivo (`docs/diagrama-er.md`).
2. Instala la extensión **Markdown Preview Mermaid Support**.
3. Pulsa `Ctrl+Shift+V` para ver el diagrama renderizado.

### Opción 2: DBeaver (ER real, conectado a la BD)

1. Descarga **DBeaver Community**: https://dbeaver.io/download/
2. `Database` → `New Database Connection` → **SQLite** → selecciona
   `backend/app/agentsync.db`.
3. Clic derecho sobre la conexión → `View Diagram` (o pestaña **ER Diagram**).

Es la forma más cómoda de explorar tablas, columnas y claves foráneas.

### Opción 3: SQLiteStudio

1. Descarga **SQLiteStudio**: https://sqlitestudio.pl/
2. `Database` → `Add Database` → `backend/app/agentsync.db`.
3. En el panel izquierdo verás el árbol de tablas y sus relaciones.

### Opción 4: en línea

- Pega el bloque Mermaid en https://mermaid.live para renderizarlo y
  exportarlo como PNG/SVG (útil para el informe).
- https://dbdiagram.io permite escribir el esquema y exportar el diagrama.

### Opción 5: ver el esquema en texto (ya tienes `sqlite3`)

```bash
cd backend
sqlite3 app/agentsync.db ".tables"     # lista de tablas
sqlite3 app/agentsync.db ".schema"     # DDL completo
sqlite3 app/agentsync.db ".schema usuarios"
```
