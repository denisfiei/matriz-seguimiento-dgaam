from pathlib import Path
import json
import re
import secrets
import tempfile
import os
import sys
from getpass import getpass
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"
SECRET_FILE = CONFIG / "flask_secret.key"
USERS_FILE = CONFIG / "usuarios.json"


def escribir_temporal(destino, contenido):
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=CONFIG,
        prefix="config_",
        suffix=".tmp",
        delete=False
    ) as temporal:
        temporal.write(contenido)
        return Path(temporal.name)


def configurar():
    CONFIG.mkdir(parents=True, exist_ok=True)

    if SECRET_FILE.exists() or USERS_FILE.exists():
        print("ERROR: Ya existe una configuración de autenticación.")
        print("No se modificó ningún archivo.")
        print("Este instalador está diseñado para una instalación nueva.")
        return 1

    print("\nCONFIGURACIÓN DEL ADMINISTRADOR DE LA MATRIZ DGAAM")
    print("-" * 52)

    correo = input("Correo del administrador: ").strip().lower()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
        print("ERROR: El correo no tiene un formato válido.")
        return 1

    clave = getpass("Nueva contraseña (mínimo 12 caracteres): ")
    confirmacion = getpass("Confirma la contraseña: ")

    if len(clave) < 12:
        print("ERROR: La contraseña debe tener al menos 12 caracteres.")
        return 1

    if clave != confirmacion:
        print("ERROR: Las contraseñas no coinciden.")
        return 1

    hash_password = generate_password_hash(clave)
    del clave
    del confirmacion

    usuarios = {correo: hash_password}

    contenido_usuarios = json.dumps(
        usuarios,
        ensure_ascii=False,
        indent=2
    )

    contenido_secreto = secrets.token_hex(32) + "\n"

    temporal_secret = None
    temporal_users = None

    try:
        temporal_secret = escribir_temporal(
            SECRET_FILE, contenido_secreto
        )
        temporal_users = escribir_temporal(
            USERS_FILE, contenido_usuarios
        )

        if SECRET_FILE.exists() or USERS_FILE.exists():
            raise RuntimeError(
                "La configuración apareció durante la instalación."
            )

        os.replace(temporal_secret, SECRET_FILE)
        temporal_secret = None

        os.replace(temporal_users, USERS_FILE)
        temporal_users = None

        print("\nCONFIGURACIÓN COMPLETADA")
        print(f"Administrador creado: {correo}")
        print("Clave secreta de Flask: generada")
        print("Contraseña: almacenada mediante hash seguro")
        print("No se muestra ni se guarda la contraseña en texto plano.")

        return 0

    except Exception as error:
        print(f"ERROR durante la configuración: {error}")

        if SECRET_FILE.exists() and not USERS_FILE.exists():
            SECRET_FILE.unlink()

        return 1

    finally:
        for temporal in (temporal_secret, temporal_users):
            if temporal and temporal.exists():
                temporal.unlink()


if __name__ == "__main__":
    sys.exit(configurar())
