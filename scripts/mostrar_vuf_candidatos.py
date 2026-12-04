import pandas as pd
from pathlib import Path

p = Path("datos/procesados")
df = pd.read_csv(
    p / "vinculos_expediente_vuf_integrados.csv",
    dtype=str,
    encoding="utf-8-sig"
).fillna("")

c = df[df["tipo_vinculacion"] == "CANDIDATO_DESDE_ASUNTO"]

for _, r in c.iterrows():
    print(
        f"Expediente: {r['expediente']} | "
        f"VUF candidato: {r['vuf']} | "
        f"Valor original: {r['vuf_original']} | "
        f"Estado: {r['estado_confirmacion']} | "
        f"Filas fuente: {r['fila_origen']}"
    )

print("\nCandidatos únicos:", c[["expediente", "vuf"]].drop_duplicates().shape[0])
