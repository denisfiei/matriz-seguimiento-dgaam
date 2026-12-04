import pandas as pd
import re
from pathlib import Path

base = Path("datos/procesados")
salida = base / "vinculos_expediente_vuf.csv"

fuentes = [
    ("CONSOLIDADO 2026", "CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv", "EXPEDIENTE", "VUF"),
    ("Hoja 1", "CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv", "EXPEDIENTE", "VUF"),
    ("CARLA", "CONSOLIDADO_desde_22_04_de_2026_CARLA.csv", "EXPEDIENTE (mpd)", "VUF"),
    ("VICTORIA", "CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv", "EXPEDIENTE", "VUF"),
]

def normalizar(valor):
    valor = str(valor or "").strip().upper()
    if valor in {"", "--", "-", "NAN", "NONE"}:
        return ""
    if re.fullmatch(r"\d+\.0+", valor):
        valor = valor.split(".")[0]
    return valor

vinculos = []

for nombre_hoja, archivo, campo_exp, campo_vuf in fuentes:
    df = pd.read_csv(base / archivo, dtype=str).fillna("")

    for _, fila in df.iterrows():
        exp_original = str(fila.get(campo_exp, "")).strip()
        vuf_original = str(fila.get(campo_vuf, "")).strip()

        exp = normalizar(exp_original)
        vuf = normalizar(vuf_original)

        if not exp or not vuf:
            continue

        vinculos.append({
            "expediente": exp,
            "vuf": vuf,
            "expediente_original": exp_original,
            "vuf_original": vuf_original,
            "hoja_auditada": nombre_hoja,
            "archivo_origen": fila.get("archivo_origen", archivo),
            "hoja_origen": fila.get("hoja_origen", nombre_hoja),
            "fila_origen": fila.get("fila_origen", ""),
            "tipo_vinculacion": "OBSERVADA_EN_MISMA_FILA",
        })

resultado = pd.DataFrame(vinculos)
resultado.to_csv(salida, index=False, encoding="utf-8-sig")

print("RELACIONES EXPEDIENTE - VUF")
print(f"Filas conservadas: {len(resultado)}")
print(f"Expedientes distintos: {resultado['expediente'].nunique()}")
print(f"VUF distintos: {resultado['vuf'].nunique()}")
print(f"Pares distintos: {resultado[['expediente', 'vuf']].drop_duplicates().shape[0]}")
print(f"Pares repetidos en filas: {len(resultado) - resultado[['expediente', 'vuf']].drop_duplicates().shape[0]}")
print(f"Archivo generado: {salida}")
