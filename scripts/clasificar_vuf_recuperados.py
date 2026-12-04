import pandas as pd
from pathlib import Path

base = Path("datos/procesados")

rec = pd.read_csv(base/"vuf_recuperados_auditoria.csv", dtype=str).fillna("")
maestro = pd.read_csv(base/"solicitudes_maestro_con_ubigeo.csv", dtype=str).fillna("")

conocidos = set(maestro["solicitud_id_extraido"].str.strip())
rec["existe_en_maestro"] = rec["solicitud_numero_recuperada"].isin(conocidos)
rec["digitos_vuf"] = rec["solicitud_numero_recuperada"].str.len()

print("VINCULOS:", len(rec))
print("VUF UNICOS:", rec["solicitud_numero_recuperada"].nunique())
print("\nCOINCIDENCIA CON MAESTRO:")
print(rec.groupby("existe_en_maestro")["solicitud_numero_recuperada"].nunique().to_string())

print("\nLONGITUD DE IDENTIFICADORES:")
print(rec.groupby(["digitos_vuf", "existe_en_maestro"])["solicitud_numero_recuperada"].nunique().to_string())

print("\nPOR HOJA:")
print(rec.groupby(["hoja_auditada", "existe_en_maestro"]).size().to_string())

print("\nIDENTIFICADORES NO ENCONTRADOS EN MAESTRO:")
nuevos = rec[~rec["existe_en_maestro"]].drop_duplicates("solicitud_numero_recuperada")
print(nuevos[["solicitud_numero_recuperada", "vuf", "expediente", "tipo_documento", "hoja_auditada"]].head(40).to_string(index=False))

rec.to_csv(base/"vuf_recuperados_clasificados.csv", index=False, encoding="utf-8-sig")
