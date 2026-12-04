-- Esquema de la Matriz DGAAM
-- Exportado desde SQLite en modo de solo lectura
-- No contiene registros de la base de datos

PRAGMA foreign_keys = ON;

-- TABLE: auditoria_carga_sheets
CREATE TABLE auditoria_carga_sheets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registro_id INTEGER NOT NULL,
            hoja TEXT NOT NULL,
            fila INTEGER NOT NULL,
            vuf_normalizado TEXT NOT NULL DEFAULT '',
            tipo_documento TEXT NOT NULL DEFAULT '',
            numero_documento TEXT NOT NULL DEFAULT '',
            eventos TEXT NOT NULL DEFAULT '',
            fecha_carga TEXT NOT NULL,
            datos_origen_json TEXT NOT NULL,
            UNIQUE(hoja, fila, vuf_normalizado, tipo_documento, numero_documento)
        );

-- TABLE: auditoria_completar_sheets
CREATE TABLE auditoria_completar_sheets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                registro_id INTEGER NOT NULL,
                hoja TEXT NOT NULL,
                fila INTEGER NOT NULL,
                fecha_actualizacion TEXT NOT NULL,
                cambios_json TEXT NOT NULL,
                datos_origen_json TEXT NOT NULL
            );

-- TABLE: auditoria_reinfo_sheets
CREATE TABLE auditoria_reinfo_sheets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            hoja TEXT,
            fila_excel INTEGER,
            ruc TEXT,
            drem_original TEXT,
            departamento_validado TEXT,
            ids_sqlite TEXT,
            criterio TEXT,
            total_resultados INTEGER,
            accion TEXT,
            detalle_json TEXT
        );

-- TABLE: registros
CREATE TABLE registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    "numero" TEXT NOT NULL DEFAULT '' , "tipo_documento" TEXT NOT NULL DEFAULT '' , "numero_resolucion_directoral" TEXT NOT NULL DEFAULT '' , "fecha_emision" TEXT NOT NULL DEFAULT '' , "numero_informe" TEXT NOT NULL DEFAULT '' , "fecha_informe" TEXT NOT NULL DEFAULT '' , "expediente" TEXT NOT NULL DEFAULT '' , "fecha_ingreso" TEXT NOT NULL DEFAULT '' , "solicitud_numero" TEXT NOT NULL DEFAULT '' , "administrado" TEXT NOT NULL DEFAULT '' , "ruc" TEXT NOT NULL DEFAULT '' , "instrumento_ambiental" TEXT NOT NULL DEFAULT '' , "actividad" TEXT NOT NULL DEFAULT '' , "codigo_actividad" TEXT NOT NULL DEFAULT '' , "distrito" TEXT NOT NULL DEFAULT '' , "provincia" TEXT NOT NULL DEFAULT '' , "departamento" TEXT NOT NULL DEFAULT '' , "decision_administrativa" TEXT NOT NULL DEFAULT '' ,
    huella TEXT NOT NULL UNIQUE,
    fecha_creacion TEXT NOT NULL,
    fecha_actualizacion TEXT NOT NULL
, numero_documento TEXT NOT NULL DEFAULT '', actividad_minera TEXT, codigo_minero TEXT);

-- TABLE: reinfo_registros
CREATE TABLE reinfo_registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ruc TEXT NOT NULL,
                id_unidad TEXT NOT NULL,
                nombre_derecho TEXT,
                departamento TEXT,
                provincia TEXT,
                distrito TEXT,
                declarante TEXT,
                estado TEXT,
                numero_fila_portal TEXT,
                fecha_carga TEXT NOT NULL,
                fuente TEXT NOT NULL,
                UNIQUE(ruc, id_unidad)
            );

-- INDEX: idx_registros_departamento
CREATE INDEX idx_registros_departamento
ON registros(departamento)
;

-- INDEX: idx_registros_expediente
CREATE INDEX idx_registros_expediente
ON registros(expediente)
;

-- INDEX: idx_registros_solicitud
CREATE INDEX idx_registros_solicitud
ON registros(solicitud_numero)
;

-- INDEX: idx_registros_tipo
CREATE INDEX idx_registros_tipo
ON registros(tipo_documento)
;
