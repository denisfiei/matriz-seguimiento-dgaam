import pandas as pd

ub = pd.read_csv("datos/catalogos/ubigeo_inei.csv", sep=";", dtype=str)

consultas = [
    ("ICA", "NAZCA", "NAZCA"),
    ("ICA", "NAZCA", "VISTA ALEGRE"),
    ("ICA", "NAZCA", "EL INGENIO"),
    ("ICA", "NAZCA", "MARCONA"),
    ("APURIMAC", "GRAU", "MAMARA"),
    ("APURIMAC", "GRAU", "MARISCAL GAMARRA"),
    ("HUANUCO", "HUANUCO", "QUISQUI"),
    ("HUANCAVELICA", "HUAYTARA", "QUITO ARMA"),
    ("APURIMAC", "AYMARAES", "HUAYLLU"),
    ("TACNA", "TARATA", "ESTIQUE PAMPA"),
    ("JUNIN", "CHUPACA", "SAN JUAN DE YSCOS"),
]

for departamento, provincia, distrito in consultas:
    fila = ub[
        (ub["DEPARTAMENTO"].str.strip().str.upper() == departamento) &
        (ub["PROVINCIA"].str.strip().str.upper() == provincia) &
        (ub["DISTRITO"].str.strip().str.upper() == distrito)
    ]

    if not fila.empty:
        for _, r in fila.iterrows():
            print(f'{r["UBIGEO_INEI"]} | {r["DEPARTAMENTO"]} | {r["PROVINCIA"]} | {r["DISTRITO"]}')
    else:
        print(f"NO ENCONTRADO | {departamento} | {provincia} | {distrito}")
