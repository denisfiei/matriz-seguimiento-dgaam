from pathlib import Path
from datetime import datetime
import sqlite3
import pandas as pd

BASE = Path.cwd()
DB = BASE / "database" / "matriz_dgaam.db"

ARCHIVO_CORRESP = (
    BASE / "auditorias" /
    "auditoria_expediente_mas_rd_20261126_191153.xlsx"
)

ARCHIVO_ACTUALIZACION = (
    BASE / "auditorias" /
    "auditoria_actualizacion_por_expediente_20261126_191653.xlsx"
)

if not DB.exists():
    raise FileNotFoundError(DB)

for archivo in (ARCHIVO_CORRESP, ARCHIVO_ACTUALIZACION):
    if not archivo.exists():
        raise FileNotFoundError(archivo)

def texto(valor):
    if pd.isna(valor):
        return ""
    return str(valor).strip()

def id_numero(valor):
    try:
        return int(float(valor))
    except (ValueError, TypeError):
        return None

def clave_fuente(df):
    columnas = ["ARCHIVO_FUENTE", "FILA_EXCEL", "NOMBRE_ARCHIVO"]
    return df[columnas].fillna("").astype(str).apply(
        lambda fila: tuple(x.strip() for x in fila), axis=1
    )

# ---------------------------------------------------------
# 1. Leer auditorías originales
# ---------------------------------------------------------

fuertes = pd.read_excel(
    ARCHIVO_CORRESP,
    sheet_name="CORRESPONDENCIAS_FUERTES",
    dtype=str
).fillna("")

manuales = pd.read_excel(
    ARCHIVO_CORRESP,
    sheet_name="REVISION_MANUAL",
    dtype=str
).fillna("")

todos = pd.read_excel(
    ARCHIVO_CORRESP,
    sheet_name="TODOS_CANDIDATOS",
    dtype=str
).fillna("")

cambios = pd.read_excel(
    ARCHIVO_ACTUALIZACION,
    sheet_name="CAMBIOS",
    dtype=str
).fillna("")

omitidos = pd.read_excel(
    ARCHIVO_ACTUALIZACION,
    sheet_name="CAMPOS_OMITIDOS",
    dtype=str
).fillna("")

sin_cambios = pd.read_excel(
    ARCHIVO_ACTUALIZACION,
    sheet_name="SIN_CAMBIOS",
    dtype=str
).fillna("")

# ---------------------------------------------------------
# 2. Consultar SQLite: solicitud_numero es el VUF actual
# ---------------------------------------------------------

ids = set()

for df in (fuertes, manuales, todos, cambios, omitidos, sin_cambios):
    columna = "ID_SQLITE" if "ID_SQLITE" in df.columns else (
        "id_sqlite" if "id_sqlite" in df.columns else None
    )
    if columna:
        ids.update(
            n for n in df[columna].map(id_numero).tolist()
            if n is not None
        )

datos_sqlite = {}

with sqlite3.connect(DB) as con:
    columnas = [
        fila[1] for fila in
        con.execute('PRAGMA table_info("registros")').fetchall()
    ]

    requeridas = [
        "id", "solicitud_numero", "expediente",
        "numero_resolucion_directoral", "numero_informe",
        "fecha_emision", "fecha_informe",
        "decision_administrativa", "administrado",
        "tipo_documento"
    ]

    faltantes = [c for c in requeridas if c not in columnas]
    if faltantes:
        raise RuntimeError(f"Faltan columnas en registros: {faltantes}")

    if ids:
        lista = sorted(ids)
        for inicio in range(0, len(lista), 900):
            lote = lista[inicio:inicio + 900]
            marcas = ",".join("?" for _ in lote)

            consulta = f"""
                SELECT
                    id,
                    solicitud_numero,
                    expediente,
                    numero_resolucion_directoral,
                    numero_informe,
                    fecha_emision,
                    fecha_informe,
                    decision_administrativa,
                    administrado,
                    tipo_documento
                FROM registros
                WHERE id IN ({marcas})
            """

            for fila in con.execute(consulta, lote):
                datos_sqlite[int(fila[0])] = {
                    "VUF_SQLITE": texto(fila[1]),
                    "EXPEDIENTE_SQLITE_ACTUAL": texto(fila[2]),
                    "RD_SQLITE_ACTUAL": texto(fila[3]),
                    "INFORME_SQLITE_ACTUAL": texto(fila[4]),
                    "FECHA_RD_SQLITE_ACTUAL": texto(fila[5]),
                    "FECHA_INFORME_SQLITE_ACTUAL": texto(fila[6]),
                    "DECISION_SQLITE_ACTUAL": texto(fila[7]),
                    "ADMINISTRADO_SQLITE": texto(fila[8]),
                    "TIPO_DOCUMENTO_SQLITE": texto(fila[9]),
                }

# ---------------------------------------------------------
# 3. Enriquecer con los valores actuales de SQLite
# ---------------------------------------------------------

def enriquecer(df, columna_id="ID_SQLITE"):
    resultado = df.copy()

    if columna_id not in resultado.columns:
        resultado[columna_id] = ""

    resultado["ID_SQLITE"] = resultado[columna_id].map(texto)

    campos = [
        "VUF_SQLITE",
        "EXPEDIENTE_SQLITE_ACTUAL",
        "RD_SQLITE_ACTUAL",
        "INFORME_SQLITE_ACTUAL",
        "FECHA_RD_SQLITE_ACTUAL",
        "FECHA_INFORME_SQLITE_ACTUAL",
        "DECISION_SQLITE_ACTUAL",
        "ADMINISTRADO_SQLITE",
        "TIPO_DOCUMENTO_SQLITE",
    ]

    for campo in campos:
        resultado[campo] = ""

    for indice, fila in resultado.iterrows():
        numero_id = id_numero(fila["ID_SQLITE"])
        actual = datos_sqlite.get(numero_id, {})

        for campo in campos:
            resultado.at[indice, campo] = actual.get(campo, "")

    # Mantener el VUF de fuente y compararlo literalmente,
    # preservando los ceros iniciales.
    if "VUF" not in resultado.columns:
        resultado["VUF"] = ""

    resultado["VUF_FUENTE"] = resultado["VUF"].map(texto)
    resultado["VUF_SQLITE"] = resultado["VUF_SQLITE"].map(texto)

    resultado["COINCIDENCIA_VUF"] = resultado.apply(
        lambda f: (
            "SIN ID / SIN VUF SQLITE"
            if not f["VUF_SQLITE"]
            else "SIN VUF FUENTE"
            if not f["VUF_FUENTE"]
            else "COINCIDE"
            if f["VUF_FUENTE"] == f["VUF_SQLITE"]
            else "DIFIERE"
        ),
        axis=1
    )

    resultado["OBSERVACION_VUF"] = resultado.apply(
        lambda f: (
            "VUF de fuente y SQLite diferentes; conservar ambos para análisis."
            if f["COINCIDENCIA_VUF"] == "DIFIERE"
            else ""
        ),
        axis=1
    )

    return resultado

todos = enriquecer(todos)
fuertes = enriquecer(fuertes)
manuales = enriquecer(manuales)

# ---------------------------------------------------------
# 4. Identificar los dos candidatos ambiguos de RD 477
# ---------------------------------------------------------

fuertes["_CLAVE_FUENTE"] = clave_fuente(fuertes)
conteo_fuente = fuertes["_CLAVE_FUENTE"].value_counts()

ambiguos = fuertes[
    fuertes["_CLAVE_FUENTE"].map(conteo_fuente).fillna(0) > 1
].copy()

ambiguos["OBSERVACION"] = (
    "La misma fila de fuente propone más de un registro SQLite. "
    "No asignar ni actualizar hasta resolver manualmente."
)

# Eliminar del historial los grupos de fuente duplicados.
fuertes_unicos = fuertes[
    fuertes["_CLAVE_FUENTE"].map(conteo_fuente).fillna(0) == 1
].copy()

fuertes_unicos["_ID_NUM"] = fuertes_unicos["ID_SQLITE"].map(id_numero)

# Excluir también IDs compartidos, por seguridad.
conteo_ids = fuertes_unicos["_ID_NUM"].value_counts()
fuertes_unicos = fuertes_unicos[
    fuertes_unicos["_ID_NUM"].map(conteo_ids).fillna(0) == 1
].copy()

if len(fuertes_unicos) != 40:
    raise RuntimeError(
        f"Se esperaban 40 correspondencias únicas; "
        f"se encontraron {len(fuertes_unicos)}. No se generará la auditoría."
    )

# ---------------------------------------------------------
# 5. Preparar historial de los 40 casos procesados
# ---------------------------------------------------------

cambios["ID_SQLITE"] = cambios["id_sqlite"].map(texto)
cambios["VUF_FUENTE_CAMBIO"] = cambios["VUF_auditoria"].map(texto)

# Unir cambios por ID, archivo y fila de Excel.
historial = fuertes_unicos.copy()
historial["ID_SQLITE"] = historial["ID_SQLITE"].map(texto)

cambios_agrupados = (
    cambios.groupby(
        ["id_sqlite", "archivo_fuente", "fila_excel", "nombre_archivo"],
        dropna=False
    )
    .apply(
        lambda g: " | ".join(
            f"{texto(r.campo)}: [{texto(r.valor_anterior)}] -> "
            f"[{texto(r.valor_nuevo)}]"
            for r in g.itertuples()
        ),
        include_groups=False
    )
    .reset_index(name="DETALLE_CAMBIOS")
)

cambios_agrupados = cambios_agrupados.rename(columns={
    "id_sqlite": "ID_SQLITE",
    "archivo_fuente": "ARCHIVO_FUENTE",
    "fila_excel": "FILA_EXCEL",
    "nombre_archivo": "NOMBRE_ARCHIVO",
})

historial = historial.merge(
    cambios_agrupados,
    on=["ID_SQLITE", "ARCHIVO_FUENTE", "FILA_EXCEL", "NOMBRE_ARCHIVO"],
    how="left"
)

historial["DETALLE_CAMBIOS"] = historial["DETALLE_CAMBIOS"].fillna("")

sin_cambios["ID_SQLITE"] = sin_cambios["id_sqlite"].map(texto)
sin_cambios["NOMBRE_ARCHIVO"] = sin_cambios["archivo"].map(texto)

claves_sin_cambio = set(zip(
    sin_cambios["ID_SQLITE"],
    sin_cambios["NOMBRE_ARCHIVO"]
))

historial["RESULTADO_ACTUALIZACION"] = historial.apply(
    lambda f: (
        "SIN CAMBIOS"
        if (f["ID_SQLITE"], f["NOMBRE_ARCHIVO"]) in claves_sin_cambio
        else "ACTUALIZADO"
    ),
    axis=1
)

# Añadir el detalle de campos omitidos a cada registro.
omitidos["ID_SQLITE"] = omitidos["id_sqlite"].map(texto)

detalle_omitidos = (
    omitidos.groupby("ID_SQLITE")
    .apply(
        lambda g: " | ".join(
            f"{texto(r.campo)}: {texto(r.valor_fuente)} "
            f"(RD archivo {texto(r.RD_ARCHIVO)}; {texto(r.motivo)})"
            for r in g.itertuples()
        ),
        include_groups=False
    )
    .reset_index(name="CAMPOS_OMITIDOS")
)

historial = historial.merge(
    detalle_omitidos,
    on="ID_SQLITE",
    how="left"
)
historial["CAMPOS_OMITIDOS"] = historial["CAMPOS_OMITIDOS"].fillna("")

# ---------------------------------------------------------
# 6. Discrepancias de VUF y número RD
# ---------------------------------------------------------

discrepancias_vuf = todos[
    todos["COINCIDENCIA_VUF"] == "DIFIERE"
].copy()

discrepancias_rd = omitidos.copy()

# Enriquecer también los cuatro casos con VUF y expediente actual.
discrepancias_rd = enriquecer(
    discrepancias_rd.rename(columns={
        "id_sqlite": "ID_SQLITE"
    })
)

# ---------------------------------------------------------
# 7. Resumen
# ---------------------------------------------------------

resumen = pd.DataFrame([
    ("Candidaturas totales", len(todos)),
    ("Correspondencias fuertes originales", len(fuertes)),
    ("Correspondencias únicas procesadas", len(historial)),
    ("Casos de revisión manual", len(manuales)),
    ("Filas ambiguas excluidas de RD 477", len(ambiguos)),
    ("Discrepancias de VUF entre fuente y SQLite", len(discrepancias_vuf)),
    ("Campos omitidos por discrepancia de número RD", len(omitidos)),
    ("Registros con VUF coincidente", int((todos["COINCIDENCIA_VUF"] == "COINCIDE").sum())),
    ("Registros con VUF diferente", int((todos["COINCIDENCIA_VUF"] == "DIFIERE").sum())),
    ("Registros sin VUF SQLite", int((todos["COINCIDENCIA_VUF"] == "SIN ID / SIN VUF SQLITE").sum())),
    ("Base de datos modificada", "NO"),
], columns=["INDICADOR", "CANTIDAD"])

# ---------------------------------------------------------
# 8. Exportar Excel consolidado
# ---------------------------------------------------------

marca = datetime.now().strftime("%Y%m%d_%H%M%S")
salida = BASE / "auditorias" / f"auditoria_integral_pendientes_vuf_expediente_rd_{marca}.xlsx"

with pd.ExcelWriter(salida, engine="openpyxl") as writer:
    resumen.to_excel(writer, sheet_name="RESUMEN", index=False)
    todos.to_excel(writer, sheet_name="TODOS_CANDIDATOS", index=False)
    manuales.to_excel(writer, sheet_name="PENDIENTES_REVISION", index=False)
    ambiguos.to_excel(writer, sheet_name="AMBIGUOS_RD477", index=False)
    discrepancias_vuf.to_excel(writer, sheet_name="DISCREPANCIAS_VUF", index=False)
    discrepancias_rd.to_excel(writer, sheet_name="RD_FUENTE_DISCREPANTE", index=False)
    historial.to_excel(writer, sheet_name="HISTORIAL_ACTUALIZACION", index=False)

    for ws in writer.book.worksheets:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

        for columna in ws.columns:
            letra = columna[0].column_letter
            maximo = max(
                len(str(c.value)) if c.value is not None else 0
                for c in columna[:100]
            )
            ws.column_dimensions[letra].width = min(max(maximo + 2, 12), 48)

print("\n===== AUDITORÍA INTEGRAL GENERADA =====")
print("Archivo:", salida)
print("\n===== RESUMEN =====")
print(resumen.to_string(index=False))
print("\nFilas ambiguas RD 477:", len(ambiguos))
print("Correspondencias únicas en historial:", len(historial))
print("Discrepancias VUF:", len(discrepancias_vuf))
print("Discrepancias RD:", len(discrepancias_rd))
print("\nSQLite consultada en modo lectura. No se modificó ningún registro.")
