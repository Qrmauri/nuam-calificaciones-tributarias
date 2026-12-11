"""Genera credenciales de Oracle Free local sin mostrarlas ni reemplazar las existentes."""
import secrets
from pathlib import Path


def create_oracle_env(project_dir):
    template = (project_dir / ".env.oracle.example").read_text(encoding="utf-8")
    for key in ("ORACLE_LOCAL_PASSWORD", "ORACLE_ADMIN_PASSWORD"):
        template = template.replace(f"{key}=\n", f"{key}={secrets.token_hex(12)}aA9\n")
    target = project_dir / ".env.oracle.local"
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(template)
    target.chmod(0o600)
    secret_dir = project_dir / ".secrets"
    secret_dir.mkdir(exist_ok=True)
    secret_dir.chmod(0o700)
    return target


if __name__ == "__main__":
    try:
        create_oracle_env(Path(__file__).resolve().parent.parent)
    except FileExistsError:
        raise SystemExit(".env.oracle.local ya existe; no se modifica ninguna contraseña.")
    print("Credenciales Oracle locales creadas; no se muestran y no deben versionarse.")
