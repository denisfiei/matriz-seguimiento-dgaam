import pandas as pd
from pathlib import Path

base = Path("datos/procesados")

fuentes = {
    "CONSOLIDADO 2026": (
        "CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv",
        "EXPEDIENTE", "VUF"
    ),
    "Hoja 1": (
        "CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv",
        "EXPEDIENTE", "VUF"
    ),
    "CARLA": (
        "CONSOLIDADO_desde_22_04_de_2026_CARLA.csv",
        "EXPEDIENTE (mpd)", "VUF"
    ),
    "VICTORIA": (
        "CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv",
        "EXPEDIENTE", "VUF"
    ),
}

for nombre, (archivo, campo_exp, campo_vuf) in fuentes.items():
    df = pd.read_csv(base / archivo, dtype=str).fillna("")

    sin_exp = df[campo_exp].str.strip().eq("").sum()
    sin_vuf = df[campo_vuf].str.strip().isin(["", "--"]).sum()

    print(f"\n{nombre}")
    print(f"  Registros: {len(df)}")
    print(f"  Sin expediente: {sin_exp}")
    print(f"  Sin VUF: {sin_vuf}")
    print(f"  Filas de origen identificadas: {df['fila_origen'].notna().sum()}")
    print(f"  Expedientes distintos: {df[campo_exp].nunique() - int(sin_exp > 0)}")
    print(f"  VUF distintos: {df[campo_vuf].nunique() - int(sin_vuf > 0)}")

print("\nAUDITORÍA TERMINADA. NO SE ELIMINARON REGISTROS.")
