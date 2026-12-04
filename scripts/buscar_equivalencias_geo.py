import pandas as pd
import unicodedata, re
from difflib import SequenceMatcher

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "").strip().upper())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s)

ub = pd.read_csv("datos/catalogos/ubigeo_inei.csv", sep=";", dtype=str)

catalogo = [
    tuple(norm(x) for x in fila)
    for fila in ub[["DEPARTAMENTO", "PROVINCIA", "DISTRITO"]].values
]

pendientes = [
    ("ICA", "NASCA", "NASCA"),
    ("ICA", "NASCA", "VISTA ALEGRE"),
    ("ICA", "NASCA", "EL INGENIO"),
    ("ICA", "NASCA", "MARCONA"),
    ("APURIMAC", "GRAU", "GAMARRA"),
]

for depto, provincia, distrito in pendientes:
    resultados = []

    for d, p, dist in catalogo:
        if d != depto:
            continue

        similitud_prov = SequenceMatcher(None, provincia, p).ratio()
        similitud_dist = SequenceMatcher(None, distrito, dist).ratio()
        puntaje = (similitud_prov + similitud_dist) / 2

        resultados.append((puntaje, p, dist, similitud_prov, similitud_dist))

    resultados.sort(reverse=True)

    print(f"\nORIGEN: {depto} - {provincia} - {distrito}")
    for puntaje, p, dist, sp, sd in resultados[:5]:
        print(
            f"  {depto} - {p} - {dist} | "
            f"total {puntaje:.0%} | provincia {sp:.0%} | distrito {sd:.0%}"
        )
