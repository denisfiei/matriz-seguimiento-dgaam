import pandas as pd
import re
from pathlib import Path
from itertools import combinations

base = Path("datos/procesados")

fuentes = {
    "CONSOLIDADO 2026": ("CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv", "EXPEDIENTE", "VUF"),
    "Hoja 1": ("CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv", "EXPEDIENTE", "VUF"),
    "CARLA": ("CONSOLIDADO_desde_22_04_de_2026_CARLA.csv", "EXPEDIENTE (mpd)", "VUF"),
    "VICTORIA": ("CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv", "EXPEDIENTE", "VUF"),
}

def normalizar(valor):
    valor = str(valor or "").strip().upper()
    if valor in {"", "--", "-", "NAN", "NONE"}:
        return ""
    if re.fullmatch(r"\d+\.0+", valor):
        valor = valor.split(".")[0]
    return valor

datos = {}

for nombre, (archivo, campo_exp, campo_vuf) in fuentes.items():
    df = pd.read_csv(base / archivo, dtype=str).fillna("")
    expedientes = {normalizar(x) for x in df[campo_exp]}
    vufs = {normalizar(x) for x in df[campo_vuf]}

    expedientes.discard("")
    vufs.discard("")

    datos[nombre] = {
        "expedientes": expedientes,
        "vufs": vufs,
    }

    print(f"\n{nombre}")
    print(f"  Expedientes únicos válidos: {len(expedientes)}")
    print(f"  VUF únicos válidos: {len(vufs)}")

print("\n" + "=" * 60)
print("COINCIDENCIAS ENTRE HOJAS")
print("=" * 60)

for a, b in combinations(datos, 2):
    exp = datos[a]["expedientes"] & datos[b]["expedientes"]
    vuf = datos[a]["vufs"] & datos[b]["vufs"]

    print(f"\n{a} / {b}")
    print(f"  Expedientes compartidos: {len(exp)}")
    print(f"  VUF compartidos: {len(vuf)}")

print("\nAUDITORÍA DE IDENTIFICADORES TERMINADA.")
