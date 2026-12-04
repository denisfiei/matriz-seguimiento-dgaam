from pathlib import Path

archivos = [
    "app.py",
    "dashboard/templates/index.html",
    "dashboard/static/js/dashboard.js",
    "dashboard/static/css/app.css"
]

for nombre in archivos:
    p = Path(nombre)
    print("\n" + "=" * 85)
    print("ARCHIVO:", nombre)
    print("=" * 85)

    if not p.exists():
        print("NO EXISTE")
        continue

    lineas = p.read_text(encoding="utf-8").splitlines()

    if nombre == "app.py":
        claves = ("def dashboard", "def api_resumen", "def api_catalogos",
                  "def api_indicadores", "@app.route", "Flask(")
        indices = [
            i for i, linea in enumerate(lineas)
            if any(k in linea for k in claves)
        ]
        mostradas = set()
        for i in indices:
            inicio, fin = max(0, i - 2), min(len(lineas), i + 12)
            if any(n in mostradas for n in range(inicio, fin)):
                continue
            print(f"\n--- Líneas {inicio+1}-{fin} ---")
            for n in range(inicio, fin):
                print(f"{n+1:4}: {lineas[n]}")
                mostradas.add(n)
    else:
        print("Líneas:", len(lineas))
        for i, linea in enumerate(lineas[:240], 1):
            print(f"{i:4}: {linea}")
        if len(lineas) > 240:
            print("... archivo continúa ...")

