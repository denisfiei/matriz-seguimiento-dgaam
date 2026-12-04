import runpy
from pathlib import Path
import re

g = runpy.run_path("scripts/diagnostico_datos.py")
leer = g["leer_excel"]
base = Path("datos/originales")

a = leer(base / "APROBADOS.xlsx")["FORMALIZADOS"]
d = leer(base / "DESAPROBADOS.xlsx")["Sheet1"]

aprobados = {}
for n, c in a:
    if n >= 5:
        sol = c.get(1, "").strip()
        if sol:
            aprobados[sol] = c

desaprobados = {}
for n, c in d:
    if n >= 2:
        m = re.match(r"\s*(\d+)", c.get(0, ""))
        if m:
            desaprobados.setdefault(m.group(1), []).append(c)

comunes = sorted(set(aprobados) & set(desaprobados))

print("\nMUESTRA DE SOLICITUDES COINCIDENTES")
for sol in comunes[:15]:
    a = aprobados[sol]
    print("\nSolicitud:", sol)
    print("  APROBADOS:", " | ".join([
        a.get(5, ""), a.get(3, ""), a.get(7, ""),
        a.get(13, "")
    ]))
    for d in desaprobados[sol]:
        print("  DESAPROBADOS:", " | ".join([
            d.get(0, ""), d.get(3, ""), d.get(5, "")
        ]))

print("\nTOTAL DE SOLICITUDES COINCIDENTES:", len(comunes))
