import pandas as pd
from pathlib import Path

p = Path("datos/procesados/revision_valores_atipicos.csv")
df = pd.read_csv(p, dtype=str).fillna("")

print("EXPEDIENTES QUE REQUIEREN REVISIÓN")
print("=" * 65)

e = df[df["revision_expediente"] != ""]
for valor, grupo in e.groupby("expediente_original", dropna=False):
    print(f"\n[{grupo['revision_expediente'].iloc[0]}] {repr(valor)}")
    print(f"  Apariciones: {len(grupo)}")
    print(f"  Hoja: {', '.join(sorted(grupo['hoja_origen'].unique()))}")
    print(f"  Filas de origen: {', '.join(grupo['fila_origen'].head(5).astype(str))}")

print("\n\nVUF EN NOTACIÓN CIENTÍFICA")
print("=" * 65)

v = df[df["revision_vuf"] == "NOTACION_CIENTIFICA"]
for _, r in v.iterrows():
    print(
        f"Original: {r['vuf_original']!r} | "
        f"Expediente: {r['expediente_original']!r} | "
        f"Hoja: {r['hoja_origen']} | "
        f"Fila: {r['fila_origen']}"
    )
