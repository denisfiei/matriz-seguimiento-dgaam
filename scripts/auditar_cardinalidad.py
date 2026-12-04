import pandas as pd
from pathlib import Path

p = Path("datos/procesados/vinculos_expediente_vuf.csv")
df = pd.read_csv(p, dtype=str).fillna("")

# Relaciones distintas, sin eliminar filas del archivo original
pares = df[["expediente", "vuf"]].drop_duplicates()

vufs_por_expediente = pares.groupby("expediente")["vuf"].nunique()
expedientes_por_vuf = pares.groupby("vuf")["expediente"].nunique()

print("AUDITORÍA DE RELACIONES")
print("=" * 55)

print("\nEXPEDIENTES")
print(f"Con un solo VUF: {(vufs_por_expediente == 1).sum()}")
print(f"Con más de un VUF: {(vufs_por_expediente > 1).sum()}")

print("\nVUF")
print(f"Con un solo expediente: {(expedientes_por_vuf == 1).sum()}")
print(f"Con más de un expediente: {(expedientes_por_vuf > 1).sum()}")

print("\nEJEMPLOS: EXPEDIENTES CON VARIOS VUF")
print(vufs_por_expediente[vufs_por_expediente > 1].sort_values(ascending=False).head(15).to_string())

print("\nEJEMPLOS: VUF CON VARIOS EXPEDIENTES")
print(expedientes_por_vuf[expedientes_por_vuf > 1].sort_values(ascending=False).head(15).to_string())

print("\nAUDITORÍA TERMINADA.")
