from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import app, conectar

cliente = app.test_client()

for campo, esperado in [
    ("fecha_emision", 3738),
    ("fecha_ingreso", 19501)
]:
    r = cliente.get(
        "/api/indicadores",
        query_string={"fecha_campo": campo}
    )
    print(f"\n--- {campo} ---")
    print("HTTP:", r.status_code)
    assert r.status_code == 200

    d = r.get_json()
    print("Total registros:", d["total_registros"])
    print("Con fecha:", d["fechas_con_dato"])
    print("Sin fecha:", d["fechas_sin_dato"])
    print("Periodo:", d["fecha_minima"], "a", d["fecha_maxima"])
    print("Tipos documentales:", len(d["tipos_documento"]))
    print("Decisiones:", len(d["decisiones"]))
    print("Departamentos:", len(d["departamentos"]))
    print("Periodos mensuales:", len(d["evolucion"]))
    print("Suma evolución:", sum(x["total"] for x in d["evolucion"]))

    assert d["total_registros"] == 21064
    assert d["fechas_con_dato"] == esperado
    assert d["fechas_sin_dato"] == 21064 - esperado
    assert sum(x["total"] for x in d["evolucion"]) == esperado

    with conectar() as db:
        total_bd = db.execute("SELECT COUNT(*) FROM registros").fetchone()[0]
    assert d["total_registros"] == total_bd

invalida = cliente.get(
    "/api/indicadores",
    query_string={"fecha_campo": "campo_inexistente"}
)
print("\nCampo inválido HTTP:", invalida.status_code)
assert invalida.status_code == 400

pagina = cliente.get("/indicadores")
print("Página indicadores HTTP:", pagina.status_code)
assert pagina.status_code == 200

print("\nTODAS LAS PRUEBAS APROBADAS.")
