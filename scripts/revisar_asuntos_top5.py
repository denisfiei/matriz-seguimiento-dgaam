import pandas as pd
from pathlib import Path

p = Path("datos/procesados")
archivos = [
    "CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv",
    "CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv",
    "CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv"
]

top = [
    "I-29128-2026", "I-26590-2026", "I-27639-2026",
    "I-31470-2026", "I-29114-2026"
]

for archivo in archivos:
    df = pd.read_csv(
        p / archivo, dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )

    ce = next((c for c in df.columns if "EXPEDIENTE" in c.upper()), None)
    ca = next((c for c in df.columns if "ASUNTO" in c.upper()), None)
    cv = next((c for c in df.columns if "VUF" in c.upper()), None)

    if not ce:
        continue

    muestra = df[df[ce].isin(top)]

    print("\nARCHIVO:", archivo)
    print("Filas encontradas:", len(muestra))

    columnas = ["fila_origen", ce]
    if cv:
        columnas.append(cv)
    if ca:
        columnas.append(ca)

    if len(muestra):
        print(muestra[columnas].to_string(index=False))
