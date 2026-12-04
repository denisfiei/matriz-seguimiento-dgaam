import pandas as pd
from pathlib import Path

carpeta = Path("datos/procesados")

entrada = pd.read_csv(
    carpeta / "revision_expedientes_multiples_vuf.csv",
    dtype=str, keep_default_na=False, encoding="utf-8-sig"
)

top = [
    "I-29128-2026", "I-26590-2026", "I-27639-2026",
    "I-31470-2026", "I-29114-2026"
]

fuentes = [
    "CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv",
    "CONSOLIDADO_desde_22_04_de_2026_CARLA.csv",
    "CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv",
    "CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv"
]

partes = []

for archivo in fuentes:
    ruta = carpeta / archivo
    if not ruta.exists():
        continue

    origen = pd.read_csv(
        ruta, dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )

    col_asunto = next(
        (c for c in origen.columns if "ASUNTO" in c.upper()), None
    )

    if col_asunto:
        partes.append(origen[[
            "archivo_origen", "hoja_origen", "fila_origen"
        ]].assign(asunto_original=origen[col_asunto]))

asuntos = pd.concat(partes, ignore_index=True).drop_duplicates(
    ["archivo_origen", "hoja_origen", "fila_origen"]
)

detalle = entrada[entrada["expediente"].isin(top)].copy()

detalle = detalle.merge(
    asuntos,
    on=["archivo_origen", "hoja_origen", "fila_origen"],
    how="left",
    validate="many_to_one"
)

salida = carpeta / "revision_top5_expedientes_vuf.csv"
detalle.to_csv(salida, index=False, encoding="utf-8-sig")

print("Vínculos originales revisados:", len(detalle))
print("Asuntos asociados:", detalle["asunto_original"].ne("").sum())
print("Asuntos sin asociación:", detalle["asunto_original"].eq("").sum())
print("\nVUF distintos por expediente:")
print(detalle.groupby("expediente")["vuf"].nunique().to_string())
print("\nArchivo corregido:", salida)
