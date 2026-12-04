import sqlite3
import pandas as pd

db = "database/matriz_dgaam.db"
ubigeo_file = "datos/catalogos/ubigeo_inei.csv"
equiv_file = "datos/catalogos/equivalencias_ubigeo.csv"

def normalizar(valor):
    if pd.isna(valor):
        return ""
    return " ".join(str(valor).strip().upper().split())

con = sqlite3.connect(db)

reg = pd.read_sql_query("""
    SELECT id, departamento, provincia, distrito
    FROM registros
""", con)

con.close()

cat = pd.read_csv(ubigeo_file, sep=";", dtype=str, encoding="utf-8-sig")
eq = pd.read_csv(equiv_file, dtype=str, encoding="utf-8-sig")

campos = ["departamento", "provincia", "distrito"]
campos_inei = ["DEPARTAMENTO", "PROVINCIA", "DISTRITO"]

for c in campos:
    reg[c] = reg[c].map(normalizar)

for c in campos_inei:
    cat[c] = cat[c].map(normalizar)

origen = ["departamento_origen", "provincia_origen", "distrito_origen"]
destino = ["departamento_inei", "provincia_inei", "distrito_inei"]

for c in origen + destino:
    eq[c] = eq[c].map(normalizar)

mapa_equiv = {}
for _, fila in eq.iterrows():
    clave = tuple(fila[c] for c in origen)
    valor = tuple(fila[c] for c in destino)
    mapa_equiv[clave] = valor

def aplicar_equivalencia(fila):
    clave = tuple(fila[c] for c in campos)
    return mapa_equiv.get(clave, clave)

reg["ubicacion_original"] = list(zip(
    reg["departamento"], reg["provincia"], reg["distrito"]
))
reg["ubicacion_cruce"] = reg.apply(aplicar_equivalencia, axis=1)

catalogo = set(zip(
    cat["DEPARTAMENTO"],
    cat["PROVINCIA"],
    cat["DISTRITO"]
))

completos = reg[
    reg[campos].ne("").all(axis=1)
].copy()

completos["coincide"] = completos["ubicacion_cruce"].map(
    lambda x: x in catalogo
)

print("=== RESULTADO DEL CRUCE TERRITORIAL ===")
print("Registros totales:", len(reg))
print("Con ubicación completa:", len(completos))
print("Sin ubicación completa:", len(reg) - len(completos))
print("Coincidencias con catálogo:", int(completos["coincide"].sum()))
print("Sin coincidencia:", int((~completos["coincide"]).sum()))

print("\n=== COBERTURA POR NIVEL ===")
departamentos = set(cat["DEPARTAMENTO"])
provincias = set(zip(cat["DEPARTAMENTO"], cat["PROVINCIA"]))

print("Departamentos coincidentes:", completos["ubicacion_cruce"].map(
    lambda x: x[0] in departamentos
).sum())

print("Provincias coincidentes:", completos["ubicacion_cruce"].map(
    lambda x: x[:2] in provincias
).sum())

print("Distritos coincidentes:", int(completos["coincide"].sum()))

print("\n=== UBICACIONES SIN COINCIDENCIA ===")
errores = completos[~completos["coincide"]]
if errores.empty:
    print("Ninguna.")
else:
    resumen = (
        errores.groupby(campos)
        .size()
        .reset_index(name="registros")
        .sort_values("registros", ascending=False)
    )
    print(resumen.head(40).to_string(index=False))

print("\n=== EQUIVALENCIAS APLICADAS ===")
print("Equivalencias cargadas:", len(mapa_equiv))
print("Registros afectados:", sum(
    originales != corregidas
    for originales, corregidas in zip(
        reg["ubicacion_original"], reg["ubicacion_cruce"]
    )
))
