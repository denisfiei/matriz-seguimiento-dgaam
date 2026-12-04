import runpy, contextlib, io, re
from pathlib import Path
from collections import defaultdict, Counter

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer = g["leer_excel"]
base = Path("datos/originales")

a = leer(base / "APROBADOS.xlsx")["FORMALIZADOS"]
d = leer(base / "DESAPROBADOS.xlsx")["Sheet1"]

aprobados = defaultdict(list)
desaprobados = defaultdict(list)
estados = Counter()

for n, c in a:
    if n >= 5 and c.get(1, "").strip():
        aprobados[c[1].strip()].append(c)

for n, c in d:
    if n >= 2:
        m = re.match(r"\s*(\d+)", c.get(0, ""))
        if m:
            solicitud = m.group(1)
            desaprobados[solicitud].append(c)
            estados[c.get(0, "").strip().split(" - ")[1] if " - " in c.get(0, "") else "SIN ESTADO"] += 1

comunes = set(aprobados) & set(desaprobados)
iguales = 0
distintos = 0

for sol in comunes:
    ca = aprobados[sol][0]
    cd = desaprobados[sol][0]
    ruc_igual = ca.get(3, "").strip() == cd.get(3, "").strip()
    nombre_igual = re.sub(r"\s+", " ", ca.get(5, "").strip().upper()) == re.sub(r"\s+", " ", cd.get(5, "").strip().upper())
    if ruc_igual and nombre_igual:
        iguales += 1
    else:
        distintos += 1

print("SOLICITUDES COINCIDENTES:", len(comunes))
print("COINCIDEN EN RUC Y ADMINISTRADO:", iguales)
print("PRESENTAN DIFERENCIAS:", distintos)
print("\nESTADOS EN DESAPROBADOS:")
for estado, cantidad in estados.most_common():
    print(f"{estado}: {cantidad}")
