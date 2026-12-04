import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta
import re

base = Path("datos/procesados")
entrada = base / "matriz_final_solicitudes_documentos.csv"
salida = base / "matriz_final_consolidada.csv"

df = pd.read_csv(entrada, dtype=str).fillna("")

def limpiar_numero(v):
    v = str(v).strip()
    if not v:
        return ""
    if re.fullmatch(r"\d+\.0+", v):
        return v.split(".")[0]
    return v

def limpiar_fecha(v):
    v = str(v).strip()
    if not v:
        return ""
    try:
        n = float(v)
        if n > 20000 and n < 80000:
            return (datetime(1899, 12, 30) + timedelta(days=n)).strftime("%d/%m/%Y")
    except:
        pass
    return v

for c in [
    "numero_documento",
    "numero_resolucion_directoral",
    "numero_informe",
    "expediente"
]:
    df[c] = df[c].map(limpiar_numero)

df["fecha_emision"] = df["fecha_emision"].map(limpiar_fecha)

def clave_documento(r):
    if not r["tipo_documento"].strip():
        return None

    anio = ""
    try:
        anio = r["fecha_emision"][-4:]
    except:
        pass

    informe = r["numero_informe"].strip()
    # 898-2026 y 898.0 representan el mismo número si corresponde al año de emisión.
    if anio and re.fullmatch(r"\d+-" + re.escape(anio), informe):
        informe = informe.split("-")[0]

    return (
        r["solicitud_numero"].strip(),
        r["tipo_documento"].strip().upper().replace(" ", ""),
        r["numero_documento"].strip(),
        r["numero_resolucion_directoral"].strip(),
        informe,
        r["expediente"].strip(),
        r["fecha_emision"].strip()
    )

df["_clave"] = df.apply(clave_documento, axis=1)

# Las solicitudes sin documento se conservan; los actos repetidos se consolidan.
documentos = df[df["_clave"].notna()].copy()
solicitudes_sin_documento = df[df["_clave"].isna()].copy()

auditoria = documentos[documentos.duplicated("_clave", keep=False)].copy()
auditoria.drop(columns=["_clave"]).to_csv(
    base / "auditoria_documentos_repetidos.csv",
    index=False, encoding="utf-8-sig"
)

consolidados = []
for _, grupo in documentos.groupby("_clave", sort=False):
    fila = grupo.iloc[0].copy()

    # Conservar todas las procedencias ?nicas como conjuntos alineados.
    columnas_procedencia = [
        "archivo_origen", "hoja_origen", "fila_origen"
    ]
    if all(c in grupo.columns for c in columnas_procedencia):
        procedencias = []
        vistas = set()

        for valores_fila in grupo[columnas_procedencia].fillna("").astype(str).itertuples(index=False, name=None):
            procedencia = tuple(v.strip() for v in valores_fila)
            if any(procedencia) and procedencia not in vistas:
                vistas.add(procedencia)
                procedencias.append(procedencia)

        for indice, columna in enumerate(columnas_procedencia):
            fila[columna] = " | ".join(
                procedencia[indice] for procedencia in procedencias
            )

    # Para los dem?s campos se mantiene el criterio original.
    for columna in df.columns:
        if columna == "_clave" or columna in columnas_procedencia:
            continue
        valores = grupo[columna].astype(str).str.strip()
        valores = valores[valores.ne("")]
        if len(valores):
            fila[columna] = valores.iloc[0]

    consolidados.append(fila)

resultado = pd.concat(
    [pd.DataFrame(consolidados), solicitudes_sin_documento],
    ignore_index=True
).drop(columns=["_clave"], errors="ignore")

resultado["numero"] = range(1, len(resultado) + 1)
resultado.to_csv(salida, index=False, encoding="utf-8-sig")

print("MATRIZ CONSOLIDADA")
print("Filas originales:", len(df))
print("Filas finales:", len(resultado))
print("Documentos consolidados:", len(documentos) - len(consolidados))
print("Solicitudes sin documento conservadas:", len(solicitudes_sin_documento))
print("Solicitudes únicas:", resultado["solicitud_numero"].nunique())
print("Columnas:", len(resultado.columns))
print("Archivo:", salida)
