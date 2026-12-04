import re
import sqlite3
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime

import pandas as pd

BASE = Path(r"C:\proyectos\Matriz seguimiento")
DB = BASE / "database" / "matriz_dgaam.db"
FUENTES = [
    BASE / "datos" / "originales" / "RD_2025_DEPURADO_V2.xlsx",
    BASE / "datos" / "originales" / "RD_2026_DEPURADO_V2.xlsx",
]

SALIDA = BASE / "auditorias"
SALIDA.mkdir(parents=True, exist_ok=True)

def normalizar_vufs(valor):
    texto = str(valor or "").strip()
    if texto.endswith(".0") and texto[:-2].isdigit():
        texto = texto[:-2]

    encontrados = set()
    for numero in re.findall(r"(?<!\d)\d+(?!\d)", texto):
        numero = numero.lstrip("0") or "0"
        if numero != "0" and len(numero) <= 8:
            encontrados.add(numero.zfill(8))
    return sorted(encontrados)

def claves_expediente(valor):
    texto = str(valor or "").upper().strip()
    if not texto:
        return set()

    texto = texto.replace("–", "-").replace("—", "-")
    claves = set()

    # Expedientes tipo I-24127, I-24127-2026, I 24127/2026
    for numero in re.findall(r"\bI\s*[-/]?\s*0*(\d+)(?:\s*[-/]\s*(?:19|20)\d{2})?\b", texto):
        claves.add("I" + str(int(numero)))

    # Otros números de expediente o identificadores numéricos.
    # Se excluyen años de cuatro dígitos.
    for numero in re.findall(r"(?<!\d)\d{5,10}(?!\d)", texto):
        if not (1900 <= int(numero) <= 2099):
            claves.add(str(int(numero)))

    return claves

def normalizar_vuf_db(valor):
    texto = str(valor or "").strip()
    if texto.endswith(".0") and texto[:-2].isdigit():
        texto = texto[:-2]
    if texto.isdigit():
        return texto.zfill(8)
    return texto

print("\n===== VALIDACIÓN DE PENDIENTES POR VUF Y EXPEDIENTE =====")

# 1. Leer fuentes Excel
fuentes = []

for archivo in FUENTES:
    if not archivo.exists():
        raise FileNotFoundError(f"No se encontró la fuente: {archivo}")

    df = pd.read_excel(
        archivo,
        sheet_name="REGISTROS_DEPURADOS",
        dtype=str
    ).fillna("")

    for indice, fila in df.iterrows():
        vufs = normalizar_vufs(fila.get("vuf_o_solicitudes", ""))

        for vuf in vufs:
            fuentes.append({
                "VUF": vuf,
                "ARCHIVO_FUENTE": archivo.name,
                "FILA_EXCEL": indice + 2,
                "NOMBRE_ARCHIVO": fila.get("nombre_archivo", ""),
                "DECISION_FUENTE": fila.get("sentido_resolucion", ""),
                "NUMERO_RD_FUENTE": fila.get("numero_resolucion_directoral", ""),
                "FECHA_RD_FUENTE": fila.get("fecha_resolucion_directoral", ""),
                "NUMERO_INFORME_FUENTE": fila.get("numero_informe", ""),
                "FECHA_INFORME_FUENTE": fila.get("fecha_informe", ""),
                "EXPEDIENTE_FUENTE": fila.get("expedientes_referencia", ""),
            })

# Evitar contar dos veces el mismo VUF dentro de una misma fila fuente.
fuentes_unicas = {}
for r in fuentes:
    clave = (r["ARCHIVO_FUENTE"], r["FILA_EXCEL"], r["VUF"])
    fuentes_unicas[clave] = r
fuentes = list(fuentes_unicas.values())

conteo_vuf = Counter(r["VUF"] for r in fuentes)
vuf_ambiguos = {v for v, n in conteo_vuf.items() if n > 1}

# 2. Leer SQLite en modo SOLO LECTURA
uri = DB.resolve().as_uri() + "?mode=ro"
con = sqlite3.connect(uri, uri=True)

columnas = [
    x[1] for x in con.execute("PRAGMA table_info(registros)").fetchall()
]

requeridas = [
    "id", "tipo_documento", "solicitud_numero",
    "numero_resolucion_directoral", "numero_informe", "expediente"
]
faltantes = [c for c in requeridas if c not in columnas]
if faltantes:
    raise RuntimeError(f"Faltan columnas esperadas en SQLite: {faltantes}")

db_rows = con.execute("""
    SELECT id, tipo_documento, solicitud_numero,
           numero_resolucion_directoral, numero_informe, expediente
    FROM registros
    WHERE UPPER(TRIM(tipo_documento)) = 'RD'
""").fetchall()

con.close()

registros_db = []
por_vuf = defaultdict(list)

for r in db_rows:
    registro = {
        "ID_SQLITE": r[0],
        "VUF_SQLITE": normalizar_vuf_db(r[2]),
        "RD_SQLITE": r[3] or "",
        "INFORME_SQLITE": r[4] or "",
        "EXPEDIENTE_SQLITE": r[5] or "",
    }
    registro["CLAVES_EXPEDIENTE"] = claves_expediente(
        registro["EXPEDIENTE_SQLITE"]
    )
    registros_db.append(registro)
    por_vuf[registro["VUF_SQLITE"]].append(registro)

# 3. Clasificar VUF pendientes según la ejecución anterior
pendientes = []
for r in fuentes:
    vuf = r["VUF"]
    filas = por_vuf.get(vuf, [])

    if vuf in vuf_ambiguos:
        motivo = "VUF_REPETIDO_EN_FUENTES"
    elif len(filas) > 1:
        motivo = "VARIAS_FILAS_RD_SQLITE"
    elif len(filas) == 0:
        motivo = "SIN_FILA_RD_SQLITE"
    else:
        continue  # Caso ya procesado en la actualización anterior.

    item = dict(r)
    item["MOTIVO_PENDIENTE"] = motivo
    item["FILAS_RD_SQLITE_MISMO_VUF"] = len(filas)
    pendientes.append(item)

# 4. Comparar expedientes contra todos los registros RD de SQLite
candidatos = []
sin_candidato = []

for fuente in pendientes:
    claves_fuente = claves_expediente(fuente["EXPEDIENTE_FUENTE"])
    vuf = fuente["VUF"]

    encontrados = []

    for db in registros_db:
        claves_db = db["CLAVES_EXPEDIENTE"]
        comunes = claves_fuente.intersection(claves_db)

        if comunes:
            mismo_vuf = db["VUF_SQLITE"] == vuf
            encontrados.append((db, comunes, mismo_vuf))

    if encontrados:
        # Prioriza mismo VUF, luego coincidencia de expediente.
        encontrados.sort(
            key=lambda x: (not x[2], x[0]["ID_SQLITE"])
        )

        for db, comunes, mismo_vuf in encontrados:
            candidatos.append({
                "VUF_FUENTE": vuf,
                "MOTIVO_PENDIENTE": fuente["MOTIVO_PENDIENTE"],
                "ARCHIVO_FUENTE": fuente["ARCHIVO_FUENTE"],
                "FILA_EXCEL": fuente["FILA_EXCEL"],
                "NOMBRE_ARCHIVO": fuente["NOMBRE_ARCHIVO"],
                "RD_FUENTE": fuente["NUMERO_RD_FUENTE"],
                "INFORME_FUENTE": fuente["NUMERO_INFORME_FUENTE"],
                "EXPEDIENTE_FUENTE": fuente["EXPEDIENTE_FUENTE"],
                "ID_SQLITE_CANDIDATO": db["ID_SQLITE"],
                "VUF_SQLITE": db["VUF_SQLITE"],
                "RD_SQLITE": db["RD_SQLITE"],
                "INFORME_SQLITE": db["INFORME_SQLITE"],
                "EXPEDIENTE_SQLITE": db["EXPEDIENTE_SQLITE"],
                "CLAVE_EXPEDIENTE_COINCIDENTE": ", ".join(sorted(comunes)),
                "VUF_COINCIDE": "SI" if mismo_vuf else "NO",
                "CRITERIO": (
                    "VUF Y EXPEDIENTE"
                    if mismo_vuf else "EXPEDIENTE; VUF DIFERENTE"
                ),
                "DECISION_FUENTE": fuente["DECISION_FUENTE"],
                "FECHA_RD_FUENTE": fuente["FECHA_RD_FUENTE"],
                "FECHA_INFORME_FUENTE": fuente["FECHA_INFORME_FUENTE"],
            })
    else:
        item = dict(fuente)
        item["CLAVES_EXPEDIENTE_EXTRAIDAS"] = ", ".join(
            sorted(claves_fuente)
        )
        sin_candidato.append(item)

# 5. Resumen
resumen = [
    {"INDICADOR": "VUF distintos en fuentes", "CANTIDAD": len(conteo_vuf)},
    {"INDICADOR": "Filas fuente VUF", "CANTIDAD": len(fuentes)},
    {"INDICADOR": "VUF repetidos en fuentes", "CANTIDAD": len(vuf_ambiguos)},
    {"INDICADOR": "VUF únicos en fuentes", "CANTIDAD": len(conteo_vuf) - len(vuf_ambiguos)},
    {"INDICADOR": "Filas RD SQLite revisadas", "CANTIDAD": len(registros_db)},
    {"INDICADOR": "Filas fuente pendientes", "CANTIDAD": len(pendientes)},
    {"INDICADOR": "Candidatos encontrados por expediente", "CANTIDAD": len(candidatos)},
    {"INDICADOR": "Pendientes sin candidato por expediente", "CANTIDAD": len(sin_candidato)},
    {"INDICADOR": "Ejecución", "CANTIDAD": "SOLO LECTURA - SIN CAMBIOS EN SQLITE"},
]

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
archivo_salida = SALIDA / f"validacion_pendientes_vuf_expediente_{timestamp}.xlsx"
archivo_txt = SALIDA / f"resumen_validacion_pendientes_{timestamp}.txt"

# 6. Crear Excel
with pd.ExcelWriter(archivo_salida, engine="openpyxl") as writer:
    pd.DataFrame(resumen).to_excel(
        writer, sheet_name="RESUMEN", index=False
    )
    pd.DataFrame(pendientes).to_excel(
        writer, sheet_name="PENDIENTES", index=False
    )
    pd.DataFrame(candidatos).to_excel(
        writer, sheet_name="CANDIDATOS_EXPEDIENTE", index=False
    )
    pd.DataFrame(sin_candidato).to_excel(
        writer, sheet_name="SIN_CANDIDATO", index=False
    )

    for ws in writer.book.worksheets:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for columna in ws.columns:
            max_len = max(
                len(str(c.value or "")) for c in columna
            )
            letra = columna[0].column_letter
            ws.column_dimensions[letra].width = min(max(max_len + 2, 12), 45)

# 7. Crear resumen TXT
with open(archivo_txt, "w", encoding="utf-8") as f:
    f.write("VALIDACIÓN DE PENDIENTES POR VUF Y EXPEDIENTE\n")
    f.write(f"Fecha: {datetime.now().isoformat(timespec='seconds')}\n\n")
    for item in resumen:
        f.write(f"{item['INDICADOR']}: {item['CANTIDAD']}\n")
    f.write("\nNo se modificó la base de datos.\n")

print("\n===== VALIDACIÓN TERMINADA =====")
for item in resumen:
    print(f"{item['INDICADOR']}: {item['CANTIDAD']}")

print("\nExcel:", archivo_salida)
print("Resumen:", archivo_txt)
print("\nLa base SQLite no fue modificada.")
