import pandas as pd
from pathlib import Path
import re

p = Path("datos/procesados")
s = pd.read_csv(p/"solicitudes_maestro_con_ubigeo.csv", dtype=str).fillna("")
d = pd.read_csv(p/"matriz_documental_con_vinculos.csv", dtype=str).fillna("")

def norm(x):
    x = str(x).strip()
    return x[:-2] if re.fullmatch(r"\d+\.0", x) else x

sol = set(s["id_solicitud"].map(norm))
print("SOLICITUDES ÚNICAS:", len(sol))

for c in ["vuf", "vuf_vinculo", "vuf_original"]:
    valores = set(d[c].map(norm)) - {""}
    cruces = sol & valores
    print(f"\n{c}:")
    print("VUF únicos:", len(valores))
    print("Coincidencias con solicitudes:", len(cruces))
    print("Ejemplos coincidentes:", list(cruces)[:12])
    print("Ejemplos sin coincidencia:", list(valores-sol)[:12])

print("\nMUESTRA DE VUF:")
print(d[["vuf", "vuf_vinculo", "vuf_original", "expediente"]].head(15).to_string(index=False))
