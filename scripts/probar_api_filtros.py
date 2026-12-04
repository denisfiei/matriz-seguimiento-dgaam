import sys
from pathlib import Path

raiz = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(raiz))

from app import app

cliente = app.test_client()

pruebas = [
    (
        "Emisión: año 2026",
        {
            "fecha_campo": "fecha_emision",
            "periodo": "anio",
            "anio": "2026"
        }
    ),
    (
        "Emisión: junio 2026",
        {
            "fecha_campo": "fecha_emision",
            "periodo": "mes",
            "anio": "2026",
            "mes": "6"
        }
    ),
    (
        "Emisión: rango junio 2026",
        {
            "fecha_campo": "fecha_emision",
            "periodo": "rango",
            "desde": "2026-06-01",
            "hasta": "2026-06-30"
        }
    ),
    (
        "Ingreso: año 2020",
        {
            "fecha_campo": "fecha_ingreso",
            "periodo": "anio",
            "anio": "2020"
        }
    ),
    (
        "Informe: año 2026",
        {
            "fecha_campo": "fecha_informe",
            "periodo": "anio",
            "anio": "2026"
        }
    ),
    (
        "Validación: año incorrecto",
        {
            "fecha_campo": "fecha_emision",
            "periodo": "anio",
            "anio": "26"
        }
    )
]

print("=== PRUEBAS DE API ===")

for nombre, parametros in pruebas:
    respuesta = cliente.get("/api/registros", query_string=parametros)
    print(f"\n{nombre}")
    print("HTTP:", respuesta.status_code)

    datos = respuesta.get_json()

    if respuesta.status_code == 200:
        print("TOTAL:", datos["total"])
        if datos["registros"]:
            registro = datos["registros"][0]
            print("FECHA DE MUESTRA:",
                  registro.get(parametros["fecha_campo"], ""))
    else:
        print("RESPUESTA:", datos)

print("\n=== CATÁLOGOS ===")
respuesta = cliente.get("/api/catalogos")
print("HTTP:", respuesta.status_code)
print("CLAVES:", list(respuesta.get_json().keys()) if respuesta.is_json else respuesta.data.decode())

print("\n=== PRUEBA COMBINADA ===")
respuesta = cliente.get(
    "/api/registros",
    query_string={
        "fecha_campo": "fecha_emision",
        "periodo": "anio",
        "anio": "2026",
        "limite": 5,
        "pagina": 1
    }
)
print("HTTP:", respuesta.status_code)
if respuesta.is_json and respuesta.status_code == 200:
    print("TOTAL:", respuesta.json["total"])
    print("FILAS DEVUELTAS:", len(respuesta.json["registros"]))
