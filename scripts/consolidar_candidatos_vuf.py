import pandas as pd
from pathlib import Path

carpeta = Path("datos/procesados")
entrada = carpeta / "candidatos_vuf_desde_asunto.csv"
salida = carpeta / "candidatos_vuf_unicos.csv"

df = pd.read_csv(entrada, dtype=str, keep_default_na=False, encoding="utf-8-sig")
df = df[df["vuf_candidato_asunto"].str.strip() != ""].copy()

# Normalizar únicamente el expediente numérico terminado en .0
df["expediente_normalizado"] = df["expediente_original"].str.strip()
df["expediente_normalizado"] = df["expediente_normalizado"].str.replace(
    r"^(\d+)\.0+$", r"\1", regex=True
)

resultado = (
    df.groupby(
        ["expediente_normalizado", "vuf_candidato_asunto"],
        dropna=False
    )
    .agg(
        expediente_original=("expediente_original", lambda x: " | ".join(sorted(set(x)))),
        vuf_original=("vuf_original", lambda x: " | ".join(sorted(set(x)))),
        archivos_origen=("archivo_origen", lambda x: " | ".join(sorted(set(x)))),
        filas_origen=("fila_origen", lambda x: " | ".join(sorted(set(x)))),
        cantidad_registros_origen=("archivo_origen", "size")
    )
    .reset_index()
)

resultado["estado_vinculacion"] = "CANDIDATO_NO_CONFIRMADO"
resultado.to_csv(salida, index=False, encoding="utf-8-sig")

print("Vinculaciones candidatas únicas:", len(resultado))
print("Expedientes:", resultado["expediente_normalizado"].nunique())
print("VUF distintos:", resultado["vuf_candidato_asunto"].nunique())
print("Archivo generado:", salida)
print(resultado[[
    "expediente_normalizado",
    "vuf_candidato_asunto",
    "cantidad_registros_origen"
]].to_string(index=False))
