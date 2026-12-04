import pandas as pd
from pathlib import Path

b = Path("datos/procesados")
docs = pd.read_csv(b/"matriz_documental_con_vinculos.csv", dtype=str).fillna("")
rec = pd.read_csv(b/"vuf_recuperados_clasificados.csv", dtype=str).fillna("")

def normalizar(x):
    x = str(x).strip()
    if x.endswith(".0"):
        x = x[:-2]
    return x.zfill(8) if x.isdigit() else ""

# VUF identificados en filas que ya tienen vinculo
base_vuf = set()
for x in docs["vuf_vinculo"]:
    n = normalizar(x)
    if len(n) == 8:
        base_vuf.add(n)

rec["aparece_en_otros_vuf"] = rec["solicitud_numero_recuperada"].isin(base_vuf)

print("VUF DISTINTOS EN DOCUMENTOS VINCULADOS:", len(base_vuf))
print("\nCANDIDATOS QUE TAMBIEN APARECEN EN OTROS VUF:")
print(rec.groupby("aparece_en_otros_vuf")["solicitud_numero_recuperada"].nunique().to_string())

print("\nDETALLE DE COINCIDENCIAS:")
coinciden = rec[rec["aparece_en_otros_vuf"]].drop_duplicates("solicitud_numero_recuperada")
print(coinciden[["solicitud_numero_recuperada","vuf","expediente","tipo_documento","hoja_auditada"]].head(40).to_string(index=False))

rec.to_csv(b/"vuf_recuperados_con_contraste.csv", index=False, encoding="utf-8-sig")
