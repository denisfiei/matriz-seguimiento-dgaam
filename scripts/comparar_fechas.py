import runpy, contextlib, io, re
from pathlib import Path
from collections import Counter

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer = g["leer_excel"]
base = Path("datos/originales")

a = leer(base / "APROBADOS.xlsx")["FORMALIZADOS"]
d = leer(base / "DESAPROBADOS.xlsx")["Sheet1"]

aprobados = {}
desaprobados = {}

for n, c in a:
    if n >= 5 and c.get(1, "").strip():
        aprobados[c[1].strip()] = c

for n, c in d:
    if n >= 2:
        m = re.match(r"\s*(\d+)", c.get(0, ""))
        if m:
            desaprobados.setdefault(m.group(1), []).append(c)

comunes = set(aprobados) & set(desaprobados)
coinciden = 0
difieren = 0
sin_fecha = 0
muestra = []

for sol in sorted(comunes):
    fa = aprobados[sol].get(2, "").strip()
    fd = desaprobados[sol][0].get(1, "").strip()

    if not fa or not fd:
        sin_fecha += 1
    elif fa == fd:
        coinciden += 1
    else:
        difieren += 1
        if len(muestra) < 12:
            muestra.append((sol, fa, fd))

print("FECHAS IGUALES:", coinciden)
print("FECHAS DIFERENTES:", difieren)
print("ALGUNA FECHA VACÍA:", sin_fecha)
print("\nMUESTRA DE DIFERENCIAS:")
for x in muestra:
    print("Solicitud:", x[0], "| APROBADOS:", x[1], "| DESAPROBADOS:", x[2])
