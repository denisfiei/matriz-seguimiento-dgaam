import pandas as pd
import re
from pathlib import Path

p = Path("datos/procesados")
archivo = p / "CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv"
df = pd.read_csv(archivo, dtype=str, keep_default_na=False, encoding="utf-8-sig")

top = ["I-29128-2026", "I-26590-2026", "I-27639-2026",
       "I-31470-2026", "I-29114-2026"]

m = df[df["EXPEDIENTE"].isin(top)].copy()

def clasificar(v):
    v = str(v).strip()
    if not v or v in {"--", "---", "-"}:
        return "VACIO_O_MARCADOR"
    if "\n" in v or "\r" in v:
        return "VARIOS_VALORES_O_REFERENCIA_EN_LINEAS"
    if re.fullmatch(r"\d+(?:\.0+)?", v):
        return "NUMERICO_INDIVIDUAL"
    return "TEXTO_O_REFERENCIA"

m["clasificacion_vuf"] = m["VUF"].apply(clasificar)

salida = p / "revision_vuf_top5_celdas.csv"
m[[
    "archivo_origen", "hoja_origen", "fila_origen",
    "EXPEDIENTE", "VUF", "Asunto", "clasificacion_vuf"
]].to_csv(salida, index=False, encoding="utf-8-sig")

print("Filas revisadas:", len(m))
print("\nClasificación:")
print(m["clasificacion_vuf"].value_counts().to_string())
print("\nValores que requieren revisión:")
print(m[m["clasificacion_vuf"] != "NUMERICO_INDIVIDUAL"][
    ["EXPEDIENTE", "fila_origen", "VUF", "clasificacion_vuf"]
].to_string(index=False))
print("\nArchivo:", salida)
