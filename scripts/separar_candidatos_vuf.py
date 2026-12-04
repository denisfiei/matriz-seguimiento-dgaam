import pandas as pd
from pathlib import Path

carpeta = Path("datos/procesados")
entrada = carpeta / "revision_vuf_notacion_cientifica.csv"
salida = carpeta / "candidatos_vuf_desde_asunto.csv"

df = pd.read_csv(entrada, dtype=str, keep_default_na=False, encoding="utf-8-sig")
filas = []

for _, r in df.iterrows():
    candidatos = [x.strip() for x in r["candidatos_vuf"].split(";") if x.strip()]

    if not candidatos:
        candidatos = [""]

    for numero in candidatos:
        filas.append({
            "archivo_origen": r["archivo_origen"],
            "fila_origen": r["fila_origen"],
            "expediente_original": r["expediente_original"],
            "vuf_original": r["vuf_original"],
            "vuf_candidato_asunto": numero,
            "asunto_original": r["asunto_original"],
            "estado_vinculacion": (
                "CANDIDATO_NO_CONFIRMADO" if numero else "SIN_VUF_EN_ASUNTO"
            )
        })

resultado = pd.DataFrame(filas)
resultado.to_csv(salida, index=False, encoding="utf-8-sig")

print("Filas generadas:", len(resultado))
print("Candidatos identificados:", resultado["vuf_candidato_asunto"].ne("").sum())
print("Sin candidato:", resultado["vuf_candidato_asunto"].eq("").sum())
print("Archivo:", salida)
print(resultado[[
    "expediente_original", "vuf_candidato_asunto", "estado_vinculacion"
]].to_string(index=False))
