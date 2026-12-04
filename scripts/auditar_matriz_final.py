import pandas as pd
from pathlib import Path

p = Path("datos/procesados")
m = pd.read_csv(p/"matriz_final_solicitudes_documentos.csv", dtype=str).fillna("")

print("FILAS:", len(m))
print("COLUMNAS:", len(m.columns))
print("SOLICITUDES UNICAS:", m["solicitud_numero"].nunique())
print("SOLICITUDES VACIAS:", m["solicitud_numero"].str.strip().eq("").sum())
print("DOCUMENTOS SIN TIPO:", m["tipo_documento"].str.strip().eq("").sum())
print("FILAS SIN EXPEDIENTE:", m["expediente"].str.strip().eq("").sum())

claves = ["solicitud_numero", "tipo_documento", "numero_resolucion_directoral",
          "numero_informe", "expediente", "fecha_emision"]
duplicados = m.duplicated(subset=claves, keep=False)
print("FILAS EN POSIBLES DUPLICADOS:", duplicados.sum())

print("\nDOCUMENTOS POR TIPO:")
print(m["tipo_documento"].replace("", "(SIN DOCUMENTO)").value_counts().head(20).to_string())

print("\nSOLICITUDES CON MAS DOCUMENTOS:")
print(m.groupby("solicitud_numero").size().sort_values(ascending=False).head(15).to_string())

print("\nMUESTRA DE FILAS:")
print(m.head(8).to_string(index=False))
