import pandas as pd
from pathlib import Path

carpeta = Path("datos/procesados")
df = pd.read_csv(
    carpeta / "auditoria_vinculos_validos.csv",
    dtype=str, keep_default_na=False, encoding="utf-8-sig"
)

exp_ok = df["expediente_valido"].str.strip().str.lower().eq("true")
vuf_ok = df["vuf_valido"].str.strip().str.lower().eq("true")

df = df.loc[exp_ok & vuf_ok].copy()

salida = carpeta / "cardinalidad_expediente_vuf.csv"
resumen = []

for tipo, grupo in df.groupby("tipo_vinculacion"):
    pares = grupo[["expediente", "vuf"]].drop_duplicates()

    por_exp = pares.groupby("expediente")["vuf"].nunique()
    por_vuf = pares.groupby("vuf")["expediente"].nunique()

    resumen.append({
        "tipo_vinculacion": tipo,
        "pares_unicos": len(pares),
        "expedientes": pares["expediente"].nunique(),
        "vuf": pares["vuf"].nunique(),
        "expedientes_con_varios_vuf": int((por_exp > 1).sum()),
        "vuf_en_varios_expedientes": int((por_vuf > 1).sum())
    })

resultado = pd.DataFrame(resumen)
resultado.to_csv(salida, index=False, encoding="utf-8-sig")

print(resultado.to_string(index=False))
print("\nArchivo generado:", salida)
