import pandas as pd
from pathlib import Path

p = Path("datos/procesados")
df = pd.read_csv(p / "revision_expedientes_multiples_vuf.csv",
                 dtype=str, keep_default_na=False, encoding="utf-8-sig")

top = ["I-29128-2026", "I-26590-2026", "I-27639-2026",
       "I-31470-2026", "I-29114-2026"]

df = df[df["expediente"].isin(top)]

print("Columnas de procedencia:")
print(df[["archivo_origen", "hoja_origen", "fila_origen"]]
      .drop_duplicates().head(15).to_string(index=False))

print("\nEjemplos de filas sin asunto:")
rev = pd.read_csv(p / "revision_top5_expedientes_vuf.csv",
                  dtype=str, keep_default_na=False, encoding="utf-8-sig")
print(rev[rev["asunto_original"].eq("")][
    ["expediente", "vuf", "archivo_origen", "hoja_origen", "fila_origen"]
].head(10).to_string(index=False))
