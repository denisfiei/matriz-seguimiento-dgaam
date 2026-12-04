from pathlib import Path
import pandas as pd

for ruta in sorted(Path("datos/procesados").glob("*.csv")):
    if ruta.name in ["inventario_calidad_fuentes.csv"]:
        continue
    df = pd.read_csv(ruta, sep=None, engine="python", dtype=str, nrows=2)
    print("\n" + ruta.name)
    for c in df.columns:
        print(" -", repr(c))
