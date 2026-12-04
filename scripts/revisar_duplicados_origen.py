import pandas as pd
from pathlib import Path

p = Path("datos/procesados")
d = pd.read_csv(p/"matriz_documental_con_vinculos.csv", dtype=str).fillna("")

for c in ["vuf_vinculo", "vuf"]:
    if c not in d.columns:
        d[c] = ""

f = d[
    d["vuf_vinculo"].str.contains("717", na=False) |
    d["vuf"].str.contains("717", na=False)
]

cols = [c for c in [
    "tipo_documento", "numero_documento", "numero_informe",
    "fecha_emision", "expediente", "vuf", "vuf_vinculo",
    "archivo_origen", "hoja_origen", "fila_origen",
    "hoja_auditada", "tipo_vinculacion", "estado_confirmacion"
] if c in f.columns]

print("REGISTROS DE ORIGEN PARA VUF 717:", len(f))
print(f[cols].to_string(index=False))

print("\nOTROS DUPLICADOS EXACTOS EN LA MATRIZ:")
m = pd.read_csv(p/"matriz_final_solicitudes_documentos.csv", dtype=str).fillna("")
claves = ["solicitud_numero", "tipo_documento",
          "numero_resolucion_directoral", "numero_informe",
          "expediente", "fecha_emision"]
dup = m[m.duplicated(subset=claves, keep=False)]
print("Filas:", len(dup))
print(dup[claves].head(25).to_string(index=False))
