import re
from pathlib import Path
from datetime import datetime
from collections import Counter
import pandas as pd

BASE = Path(r"C:\proyectos\Matriz seguimiento")
CARPETA = BASE / "auditorias"

archivos = sorted(
    CARPETA.glob("auditoria_clasificacion_expedientes_*.xlsx"),
    key=lambda p: p.stat().st_mtime,
    reverse=True
)
if not archivos:
    raise FileNotFoundError("No se encontró la auditoría de clasificación.")

origen = archivos[0]
df = pd.read_excel(origen, sheet_name="CANDIDATOS", dtype=str).fillna("")

def numero_rd_archivo(nombre):
    texto = str(nombre or "").upper().replace("\u200b", "").strip()
    m = re.search(r"RD[_\s-]*(\d+)[_\s-]+(20\d{2})", texto)
    if not m:
        return "", ""
    return str(int(m.group(1))), m.group(2)


def numero_rd_sqlite(valor):
    texto = str(valor or "").upper()
    # Formatos como 00636-2026-MINEM/DGAAM o simplemente 636
    m = re.search(r"^\s*0*(\d+)(?:\s*[-/]|$)", texto)
    return str(int(m.group(1))) if m else ""

def numero_rd_fuente(valor):
    texto = str(valor or "").upper()
    m = re.search(r"^\s*0*(\d+)(?:\s*[-/]|$)", texto)
    return str(int(m.group(1))) if m else ""

resultados = []

for _, fila in df.iterrows():
    rd_archivo, anio_archivo = numero_rd_archivo(
        fila.get("NOMBRE_ARCHIVO", "")
    )
    rd_sqlite = numero_rd_sqlite(fila.get("RD_SQLITE", ""))
    rd_fuente = numero_rd_fuente(fila.get("RD_FUENTE", ""))

    coincide_archivo = bool(rd_archivo and rd_sqlite and rd_archivo == rd_sqlite)
    coincide_campo_fuente = bool(rd_fuente and rd_sqlite and rd_fuente == rd_sqlite)

    tipo_exp = fila.get("TIPO_COINCIDENCIA", "")
    compartido = fila.get("ID_SQLITE_COMPARTIDO", "") == "SI"

    if tipo_exp == "EXPEDIENTE_EXACTO" and coincide_archivo and not compartido:
        clasificacion = "CORRESPONDENCIA FUERTE: EXPEDIENTE + RD"
    elif tipo_exp == "MISMO_NUMERO_ANIO_INCOMPLETO" and coincide_archivo and not compartido:
        clasificacion = "CORRESPONDENCIA FUERTE: EXPEDIENTE INCOMPLETO + RD"
    elif tipo_exp == "EXPEDIENTE_EXACTO" and coincide_archivo and compartido:
        clasificacion = "EXPEDIENTE + RD COINCIDEN, PERO ID COMPARTIDO"
    elif tipo_exp == "EXPEDIENTE_EXACTO" and not rd_archivo:
        clasificacion = "EXPEDIENTE EXACTO: FALTA RD EN NOMBRE"
    elif tipo_exp == "EXPEDIENTE_EXACTO" and rd_archivo and not coincide_archivo:
        clasificacion = "EXPEDIENTE EXACTO, RD NO COINCIDE"
    elif tipo_exp in (
        "MISMO_NUMERO_ANIO_DIFERENTE",
        "MISMO_NUMERO_ANIO_INCOMPLETO"
    ):
        clasificacion = "REVISIÓN MANUAL: AÑO DE EXPEDIENTE"
    else:
        clasificacion = "REVISIÓN MANUAL"

    nuevo = fila.to_dict()
    nuevo.update({
        "RD_ARCHIVO": rd_archivo,
        "ANIO_RD_ARCHIVO": anio_archivo,
        "RD_SQLITE_NORMALIZADA": rd_sqlite,
        "RD_FUENTE_NORMALIZADA": rd_fuente,
        "RD_ARCHIVO_COINCIDE_SQLITE": "SI" if coincide_archivo else "NO",
        "RD_FUENTE_COINCIDE_SQLITE": "SI" if coincide_campo_fuente else "NO",
        "CLASIFICACION_REFINADA": clasificacion,
    })
    resultados.append(nuevo)

salida_df = pd.DataFrame(resultados)

# Resumen por clasificación
resumen = (
    salida_df.groupby("CLASIFICACION_REFINADA")
    .size()
    .reset_index(name="CANTIDAD")
    .sort_values("CANTIDAD", ascending=False)
)

fuertes = salida_df[
    salida_df["CLASIFICACION_REFINADA"].isin([
        "CORRESPONDENCIA FUERTE: EXPEDIENTE + RD",
        "CORRESPONDENCIA FUERTE: EXPEDIENTE INCOMPLETO + RD"
    ])
].copy()

ambiguos = salida_df[
    salida_df["CLASIFICACION_REFINADA"].isin([
        "EXPEDIENTE + RD COINCIDEN, PERO ID COMPARTIDO",
        "EXPEDIENTE EXACTO: FALTA RD EN NOMBRE",
        "EXPEDIENTE EXACTO, RD NO COINCIDE",
        "REVISIÓN MANUAL: AÑO DE EXPEDIENTE",
        "REVISIÓN MANUAL"
    ])
].copy()

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
destino = CARPETA / f"auditoria_expediente_mas_rd_{timestamp}.xlsx"

with pd.ExcelWriter(destino, engine="openpyxl") as writer:
    resumen.to_excel(writer, sheet_name="RESUMEN", index=False)
    fuertes.to_excel(writer, sheet_name="CORRESPONDENCIAS_FUERTES", index=False)
    ambiguos.to_excel(writer, sheet_name="REVISION_MANUAL", index=False)
    salida_df.to_excel(writer, sheet_name="TODOS_CANDIDATOS", index=False)

    for ws in writer.book.worksheets:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col in ws.columns:
            largo = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(
                max(largo + 2, 12), 45
            )

print("===== AUDITORÍA EXPEDIENTE + RD =====")
print("Archivo de entrada:", origen)
print("\nRESUMEN:")
print(resumen.to_string(index=False))

print("\nCORRESPONDENCIAS FUERTES:", len(fuertes))
print("CASOS PARA REVISIÓN MANUAL:", len(ambiguos))
print("\nARCHIVO GENERADO:")
print(destino)
print("\nSQLITE: SOLO LECTURA. SIN MODIFICACIONES.")
