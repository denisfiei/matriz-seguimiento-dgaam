import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app

cliente = app.test_client()

def consultar_catalogos(**params):
    r = cliente.get("/api/catalogos", query_string=params)
    assert r.status_code == 200, r.data.decode()
    return r.get_json()

print("=== CATÁLOGOS GENERALES ===")
general = consultar_catalogos()
print("Departamentos:", len(general["departamentos"]))
print("Tipos documentales:", len(general["tipo_documento"]))
print("Decisiones:", len(general["decision_administrativa"]))

assert general["departamentos"], "No hay departamentos disponibles"

departamento = general["departamentos"][0]
print("\n=== PROVINCIAS POR DEPARTAMENTO ===")
por_departamento = consultar_catalogos(departamento=departamento)
print("Departamento:", departamento)
print("Provincias:", len(por_departamento["provincias"]))

assert por_departamento["provincias"], "No se encontraron provincias"

provincia = por_departamento["provincias"][0]
print("\n=== DISTRITOS POR DEPARTAMENTO Y PROVINCIA ===")
por_provincia = consultar_catalogos(
    departamento=departamento,
    provincia=provincia
)
print("Provincia:", provincia)
print("Distritos:", len(por_provincia["distritos"]))

assert por_provincia["distritos"], "No se encontraron distritos"

distrito = por_provincia["distritos"][0]

print("\n=== CONSULTA GEOGRÁFICA COMBINADA ===")
r = cliente.get("/api/registros", query_string={
    "departamento": departamento,
    "provincia": provincia,
    "distrito": distrito,
    "limite": 5
})
print("HTTP:", r.status_code)
assert r.status_code == 200, r.get_json()
print("Total:", r.json["total"])
print("Filas:", len(r.json["registros"]))

print("\n=== CONSULTA GEOGRÁFICA + FECHA ===")
r = cliente.get("/api/registros", query_string={
    "departamento": departamento,
    "fecha_campo": "fecha_emision",
    "periodo": "anio",
    "anio": "2026",
    "limite": 5
})
print("HTTP:", r.status_code)
assert r.status_code == 200, r.get_json()
print("Total:", r.json["total"])
print("Filas:", len(r.json["registros"]))

print("\n=== RESULTADO ===")
print("PRUEBAS GEOGRÁFICAS Y COMBINADAS COMPLETADAS.")
