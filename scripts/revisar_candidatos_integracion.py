import pandas as pd
from pathlib import Path

p = Path("datos/procesados")
df = pd.read_csv(p / "vinculos_expediente_vuf_integrados.csv", dtype=str, encoding="utf-8-sig").fillna("")

candidatos = df[df["tipo_vinculacion"] == "CANDIDATO_DESDE_ASUNTO"]

print("CANDIDATOS:", len(candidatos))
print("\nDetalle:")
for _, r in candidatos.iterrows():
    print(
        "Expediente:", r["expediente_original"],
        "| VUF candidato:", r["vuf_original"],
        "| Archivo:", r["archivo_origen"],
        "| Hoja:", r["hoja_origen"],
        "| Fila:", r["fila_origen"],
        "| Estado:", r.get("estado_confirmacion", "")
    )

print("\nColumnas disponibles:", list(df.columns))
