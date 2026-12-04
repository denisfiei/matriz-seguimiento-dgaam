import pandas as pd
from pathlib import Path

carpeta = Path("datos/procesados")
df = pd.read_csv(
    carpeta / "auditoria_vinculos_validos.csv",
    dtype=str, keep_default_na=False, encoding="utf-8-sig"
)

df = df[
    df["tipo_vinculacion"].eq("OBSERVADA_EN_MISMA_FILA")
    & df["expediente_valido"].str.lower().eq("true")
    & df["vuf_valido"].str.lower().eq("true")
].copy()

pares = df[["expediente", "vuf"]].drop_duplicates()
conteo = pares.groupby("expediente")["vuf"].nunique()

multiples = conteo[conteo > 1].sort_values(ascending=False)
detalle = df[df["expediente"].isin(multiples.index)].copy()
detalle["cantidad_vuf_expediente"] = detalle["expediente"].map(multiples)

detalle = detalle.sort_values(
    ["cantidad_vuf_expediente", "expediente", "vuf"],
    ascending=[False, True, True]
)

salida = carpeta / "revision_expedientes_multiples_vuf.csv"
detalle.to_csv(salida, index=False, encoding="utf-8-sig")

print("Expedientes con varios VUF:", len(multiples))
print("\nPrimeros 20 expedientes:")
print(multiples.head(20).to_string())
print("\nFilas de detalle:", len(detalle))
print("Archivo generado:", salida)
