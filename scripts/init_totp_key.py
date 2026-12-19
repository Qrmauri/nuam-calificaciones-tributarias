"""Crea una clave Fernet privada una sola vez; nunca imprime ni reemplaza claves."""
import argparse
import os
import stat
from pathlib import Path
from cryptography.fernet import Fernet


def preparar(destino):
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != 'nt' and stat.S_IMODE(destino.parent.stat().st_mode) & 0o077:
        raise ValueError('La carpeta de la clave debe ser privada (0700).')
    try:
        # Creacion exclusiva, aun si dos inicializadores se ejecutan a la vez.
        with destino.open('xb') as file:
            file.write(Fernet.generate_key())
        # Compose monta archivos conservando permisos del host. El proceso web
        # es no-root; el archivo es legible dentro del montaje. La carpeta 0700
        # impide acceder al archivo a otros usuarios del host.
        destino.chmod(0o444)
        return True
    except FileExistsError:
        Fernet(destino.read_bytes().strip())
        return False


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destino', type=Path, default=Path(__file__).resolve().parents[1] / '.secrets' / 'totp' / 'totp.key')
    args = parser.parse_args()
    try:
        nueva = preparar(args.destino)
        print('Clave TOTP privada creada; conservarla y respaldarla.' if nueva else 'Se conserva la clave TOTP existente.')
    except (OSError, ValueError):
        parser.exit(1, 'No se preparo la clave TOTP. Revisar permisos o recuperar la clave existente; no se reemplazo.\n')
