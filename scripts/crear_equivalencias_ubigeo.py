import pandas as pd
from pathlib import Path

equivalencias = [
    ["ICA", "NASCA", "NASCA", "ICA", "NAZCA", "NAZCA", "110301", "VALIDADA", "Diferencia de escritura NASCA/NAZCA"],
    ["ICA", "NASCA", "VISTA ALEGRE", "ICA", "NAZCA", "VISTA ALEGRE", "110305", "VALIDADA", "Diferencia de escritura NASCA/NAZCA"],
    ["ICA", "NASCA", "EL INGENIO", "ICA", "NAZCA", "EL INGENIO", "110303", "VALIDADA", "Diferencia de escritura NASCA/NAZCA"],
    ["ICA", "NASCA", "MARCONA", "ICA", "NAZCA", "MARCONA", "110304", "VALIDADA", "Diferencia de escritura NASCA/NAZCA"],
    ["HUANUCO", "HUANUCO", "QUISQUI (KICHKI)", "HUANUCO", "HUANUCO", "QUISQUI", "100106", "VALIDADA", "Variante de denominación"],
    ["HUANCAVELICA", "HUAYTARA", "QUITO-ARMA", "HUANCAVELICA", "HUAYTARA", "QUITO ARMA", "090609", "VALIDADA", "Diferencia de guion"],
    ["TACNA", "TARATA", "ESTIQUE-PAMPA", "TACNA", "TARATA", "ESTIQUE PAMPA", "230404", "VALIDADA", "Diferencia de guion"],
    ["JUNIN", "CHUPACA", "SAN JUAN DE ISCOS", "JUNIN", "CHUPACA", "SAN JUAN DE YSCOS", "120906", "VALIDADA", "Variante ortográfica; conservar original"],
    ["APURIMAC", "AYMARAES", "IHUAYLLO", "APURIMAC", "AYMARAES", "HUAYLLU", "030407", "PENDIENTE", "Coincidencia sugerida; requiere confirmación"],
    ["APURIMAC", "GRAU", "GAMARRA", "", "", "", "", "PENDIENTE", "No se puede distinguir entre Mamara y Mariscal Gamarra"],
]

columnas = [
    "departamento_origen", "provincia_origen", "distrito_origen",
    "departamento_inei", "provincia_inei", "distrito_inei",
    "ubigeo_inei", "estado_validacion", "observacion"
]

salida = Path("datos/catalogos/equivalencias_ubigeo.csv")
pd.DataFrame(equivalencias, columns=columnas).to_csv(
    salida, index=False, encoding="utf-8-sig"
)

print(f"Archivo creado: {salida}")
print(f"Equivalencias registradas: {len(equivalencias)}")
print("Validadas: 8")
print("Pendientes de confirmación: 2")
