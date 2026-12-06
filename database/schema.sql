-- ============================================================
-- FitoScan — Esquema de base de datos PostgreSQL
-- ============================================================

CREATE TABLE IF NOT EXISTS usuarios (
    id              SERIAL PRIMARY KEY,
    nombre          VARCHAR(120) NOT NULL,
    correo          VARCHAR(150) UNIQUE NOT NULL,
    celular         VARCHAR(30),
    password_hash   VARCHAR(255) NOT NULL,
    rol             VARCHAR(20) NOT NULL DEFAULT 'usuario' CHECK (rol IN ('usuario', 'administrador')),
    activo          BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en       TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS plantas (
    id                  SERIAL PRIMARY KEY,
    nombre_comun        VARCHAR(120) NOT NULL,
    nombre_cientifico   VARCHAR(150),
    familia             VARCHAR(120)
);

CREATE TABLE IF NOT EXISTS diagnosticos (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    planta_id       INTEGER REFERENCES plantas(id) ON DELETE SET NULL,
    enfermedad      VARCHAR(150) NOT NULL,
    confianza       NUMERIC(5, 2) NOT NULL,          -- % de confianza del modelo CNN (0-100)
    gravedad        VARCHAR(20) NOT NULL CHECK (gravedad IN ('baja', 'media', 'alta')),
    estado          VARCHAR(30),                      -- Planta sana | Enfermedad detectada
    explicacion     TEXT,
    imagen_url      VARCHAR(255),
    archivo_imagen  VARCHAR(255),
    archivo_mascara VARCHAR(255),
    archivo_mascara_binaria VARCHAR(255),
    advertencias    JSON,
    area_afectada       DOUBLE PRECISION,             -- % de tejido afectado (segmentacion)
    metodo_segmentacion VARCHAR(30),                  -- unet | heuristica_color
    version_segmentacion VARCHAR(60),
    creado_en       TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS historial (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    diagnostico_id  INTEGER NOT NULL REFERENCES diagnosticos(id) ON DELETE CASCADE,
    registrado_en   TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS consultas_chatbot (
    id                  SERIAL PRIMARY KEY,
    usuario_id          INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    conversation_id     VARCHAR(80) NOT NULL,
    mensaje_usuario     TEXT NOT NULL,
    respuesta_ia        TEXT NOT NULL,
    intencion           VARCHAR(30),                  -- TF-IDF + LogisticRegression
    confianza_intencion DOUBLE PRECISION,
    diagnostico_id      INTEGER REFERENCES diagnosticos(id),
    contexto            JSON,
    creado_en           TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS recomendaciones (
    id              SERIAL PRIMARY KEY,
    diagnostico_id  INTEGER NOT NULL REFERENCES diagnosticos(id) ON DELETE CASCADE,
    texto           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS "SEGUIMIENTOS" (
    id_seguimiento             SERIAL PRIMARY KEY,
    id_usuario                 INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    planta                     VARCHAR(120) NOT NULL,
    fecha_inicio               TIMESTAMP NOT NULL DEFAULT NOW(),
    id_diagnostico_inicial     INTEGER NOT NULL REFERENCES diagnosticos(id) ON DELETE CASCADE,
    imagen_inicial             VARCHAR(255) NOT NULL,
    archivo_imagen_inicial     VARCHAR(255) NOT NULL,
    estado_inicial             VARCHAR(40) NOT NULL,
    diagnostico_inicial        VARCHAR(150) NOT NULL,
    gravedad_inicial           VARCHAR(30) NOT NULL,
    confianza_inicial          DOUBLE PRECISION NOT NULL,
    explicacion_inicial        TEXT NOT NULL,
    recomendaciones_iniciales TEXT NOT NULL,
    observaciones              TEXT,
    area_inicial               DOUBLE PRECISION,
    metodo_area_inicial        VARCHAR(30),
    archivo_mascara_inicial    VARCHAR(255),
    archivado_en                TIMESTAMP,
    proxima_revision            DATE
);

ALTER TABLE consultas_chatbot ADD COLUMN IF NOT EXISTS cultivo_id INTEGER REFERENCES "SEGUIMIENTOS"(id_seguimiento);

CREATE TABLE IF NOT EXISTS consultas_climaticas (
    id           SERIAL PRIMARY KEY,
    usuario_id   INTEGER NOT NULL REFERENCES usuarios(id),
    cultivo_id   INTEGER REFERENCES "SEGUIMIENTOS"(id_seguimiento),
    ubicacion    VARCHAR(255) NOT NULL,
    creado_en    TIMESTAMP NOT NULL DEFAULT NOW(),
    resultado    JSON NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_consultas_climaticas_usuario_id ON consultas_climaticas(usuario_id);
CREATE INDEX IF NOT EXISTS ix_consultas_climaticas_cultivo_id ON consultas_climaticas(cultivo_id);

CREATE TABLE IF NOT EXISTS "REGISTROS_SEGUIMIENTO" (
    id_registro         SERIAL PRIMARY KEY,
    id_seguimiento      INTEGER NOT NULL REFERENCES "SEGUIMIENTOS"(id_seguimiento) ON DELETE CASCADE,
    diagnostico_id      INTEGER NOT NULL REFERENCES diagnosticos(id) ON DELETE CASCADE,
    foto_equivalente    BOOLEAN,
    fecha               TIMESTAMP NOT NULL DEFAULT NOW(),
    imagen              VARCHAR(255) NOT NULL,
    archivo_imagen      VARCHAR(255) NOT NULL,
    estado_actual       VARCHAR(40) NOT NULL,
    diagnostico_actual  VARCHAR(150) NOT NULL,
    gravedad_actual     VARCHAR(30) NOT NULL,
    confianza_actual    DOUBLE PRECISION NOT NULL,
    evolucion           VARCHAR(30) NOT NULL CHECK (evolucion IN ('Mejorando', 'Sin cambios', 'Sin cambios significativos', 'Empeorando', 'Saludable', 'No concluyente')),
    observaciones       TEXT,
    explicacion         TEXT NOT NULL,
    recomendaciones     TEXT NOT NULL,
    area_afectada       DOUBLE PRECISION,
    metodo_area         VARCHAR(30),
    archivo_mascara     VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS "SEGUIMIENTO_CULTIVO" (
    id_seguimiento       SERIAL PRIMARY KEY,
    id_usuario           INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    id_diagnostico       INTEGER NOT NULL REFERENCES diagnosticos(id) ON DELETE CASCADE,
    diagnostico_actual_id INTEGER NOT NULL REFERENCES diagnosticos(id) ON DELETE CASCADE,
    fecha                TIMESTAMP NOT NULL DEFAULT NOW(),
    estado_cultivo       VARCHAR(30) NOT NULL,
    gravedad_anterior    VARCHAR(30) NOT NULL,
    gravedad_actual      VARCHAR(30) NOT NULL,
    evolucion            VARCHAR(30) NOT NULL CHECK (evolucion IN ('Mejorando', 'Sin cambios', 'Sin cambios significativos', 'Empeorando', 'Saludable', 'No concluyente')),
    enfermedad_actual    VARCHAR(150) NOT NULL,
    confianza_actual     DOUBLE PRECISION NOT NULL,
    observaciones        TEXT,
    imagen_url           VARCHAR(255) NOT NULL,
    archivo_imagen       VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS "TRATAMIENTOS" (
    id_tratamiento       SERIAL PRIMARY KEY,
    id_usuario           INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    id_diagnostico       INTEGER NOT NULL REFERENCES diagnosticos(id) ON DELETE CASCADE,
    id_seguimiento       INTEGER REFERENCES "SEGUIMIENTOS"(id_seguimiento) ON DELETE CASCADE,
    id_registro          INTEGER REFERENCES "REGISTROS_SEGUIMIENTO"(id_registro) ON DELETE SET NULL,
    seguimiento_id       INTEGER REFERENCES "SEGUIMIENTO_CULTIVO"(id_seguimiento) ON DELETE SET NULL,
    tratamiento          TEXT NOT NULL,
    producto             VARCHAR(150) NOT NULL,
    dosis                VARCHAR(100) NOT NULL,
    costo                DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (costo >= 0),
    fecha_aplicacion     DATE NOT NULL,
    observaciones        TEXT,
    resultado            TEXT,
    impacto              VARCHAR(30)
);

CREATE TABLE IF NOT EXISTS codigos_recuperacion (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    codigo_hash     VARCHAR(64) NOT NULL,
    expira_en       TIMESTAMP NOT NULL,
    usado           BOOLEAN NOT NULL DEFAULT FALSE,
    intentos        INTEGER NOT NULL DEFAULT 0,
    creado_en       TIMESTAMP NOT NULL DEFAULT NOW()
);

-- ---------- Índices ----------
CREATE INDEX IF NOT EXISTS idx_diagnosticos_usuario ON diagnosticos(usuario_id);
CREATE INDEX IF NOT EXISTS idx_historial_usuario ON historial(usuario_id);
CREATE INDEX IF NOT EXISTS idx_consultas_conversation ON consultas_chatbot(conversation_id);
CREATE INDEX IF NOT EXISTS idx_recomendaciones_diagnostico ON recomendaciones(diagnostico_id);
CREATE INDEX IF NOT EXISTS idx_seguimiento_usuario ON "SEGUIMIENTO_CULTIVO"(id_usuario);
CREATE INDEX IF NOT EXISTS idx_tratamientos_usuario ON "TRATAMIENTOS"(id_usuario);
CREATE INDEX IF NOT EXISTS idx_seguimientos_usuario ON "SEGUIMIENTOS"(id_usuario);
CREATE INDEX IF NOT EXISTS idx_registros_seguimiento ON "REGISTROS_SEGUIMIENTO"(id_seguimiento);

-- ---------- Usuario administrador de ejemplo ----------
-- Contraseña de ejemplo "admin1234" (reemplazar el hash real generado con passlib/bcrypt).
-- INSERT INTO usuarios (nombre, correo, password_hash, rol)
-- VALUES ('Administrador', 'admin@fitoscan.com', '<hash_bcrypt>', 'administrador');
