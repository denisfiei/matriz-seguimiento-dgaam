from pathlib import Path
import re

BASE = Path(__file__).resolve().parent.parent

app = (BASE / "app.py").read_text(encoding="utf-8")
html = (BASE / "dashboard/templates/index.html").read_text(encoding="utf-8")
css = (BASE / "dashboard/static/css/app.css").read_text(encoding="utf-8")
js = (BASE / "dashboard/static/js/dashboard.js").read_text(encoding="utf-8")

checks = {
    "consulta territorial": app.count(
        "SELECT departamento, provincia, distrito\n            FROM registros"
    ),
    "bloque de agregacion": app.count(
        '''            "nombre": territorio["distrito"],
            "total": 0
        })
        distritos[codigo]["total"] += 1'''
    ),
    "respuesta API": app.count(
        '''    if nivel == "departamento":
        items = datos["departamentos"]'''
    ),
    "HTML provisional": html.count(
        '<div class="map-placeholder">'
    ),
    "carga dashboard": html.count(
        """<script src="{{ url_for('static', filename='js/dashboard.js') }}"></script>"""
    ),
    "bloque CSS": len(re.findall(
        r'\.map-placeholder\s*\{.*?\.map-placeholder p\s*\{.*?\}\s*',
        css,
        re.DOTALL
    )),
    "inicializacion JS": js.count(
        'document.addEventListener("DOMContentLoaded", cargarDashboard);'
    )
}

print("=== VERIFICACION PREVIA ===")
for nombre, cantidad in checks.items():
    print(f"{nombre}: {cantidad}")

correcto = all(cantidad == 1 for cantidad in checks.values())
print()
print("TODAS LAS COINCIDENCIAS CORRECTAS:", correcto)
