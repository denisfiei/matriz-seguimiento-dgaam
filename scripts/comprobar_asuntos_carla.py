import pandas as pd
from pathlib import Path

p = Path("datos/procesados")
archivo = p / "CONSOLIDADO_desde_22_04_de_2026_CARLA.csv"

df = pd.read_csv(archivo, dtype=str, keep_default_na=False, encoding="utf-8-sig")

print("Columnas:", list(df.columns))
print("\nRegistros de CARLA con expediente I-29128-2026:")

col_exp = next(c for c in df.columns if "EXPEDIENTE" in c.upper())
col_asunto = next(c for c in df.columns if "ASUNTO" in c.upper())

muestra = df[df[col_exp].str.strip().eq("I-29128-2026")]

print("Filas encontradas:", len(muestra))
print(muestra[[
    "fila_origen", col_exp, col_asunto
]].head(20).to_string(index=False))
