"""Valida el modelo de Compose sin motor Docker ni credenciales reales.

No imprime el modelo expandido porque en uso normal podría contener secretos.
"""

import json
import os
import secrets
import subprocess
from pathlib import Path


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_oracle_profile(project, environment):
    result = subprocess.run(
        ["docker", "compose", "--env-file", ".env.example", "-f", "compose.yaml",
         "--profile", "oracle-local", "config", "--format", "json"],
        cwd=project,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    require(result.returncode == 0, "Compose no pudo validar el perfil oracle-local.")
    oracle = json.loads(result.stdout)["services"]["oracle"]
    require(not oracle.get("ports"), "Oracle local no debe publicar puertos.")
    require(set(oracle["networks"]) == {"datos"}, "Oracle local debe permanecer en red interna.")
    require(any(m["type"] == "volume" and m["target"] == "/opt/oracle/oradata" for m in oracle["volumes"]),
            "Falta persistencia de Oracle local.")


def main():
    project = Path(__file__).resolve().parent.parent
    environment = os.environ.copy()
    for key in ("DJANGO_SECRET_KEY", "MONGO_ROOT_PASSWORD", "MONGO_APP_PASSWORD"):
        environment[key] = secrets.token_urlsafe(48)
    # No leer el .env privado del desarrollador, ni mostrar credenciales interpoladas.
    result = subprocess.run(
        ["docker", "compose", "--env-file", ".env.example", "-f", "compose.yaml", "config", "--format", "json"],
        cwd=project,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    require(result.returncode == 0, "Compose no pudo validar su configuración.")
    model = json.loads(result.stdout)
    services = model["services"]
    require(set(services) == {"web", "mongo"}, "Servicios inesperados para fase 1.")
    require(not services["mongo"].get("ports"), "MongoDB no debe publicar puertos.")
    ports = services["web"].get("ports", [])
    require(bool(ports), "Falta el puerto web local.")
    require(all(port.get("host_ip") == "127.0.0.1" for port in ports), "Web debe limitarse a loopback.")
    require(model["networks"]["datos"]["internal"], "La red de datos debe ser interna.")
    require(set(services["mongo"]["networks"]) == {"datos"}, "MongoDB debe permanecer en red interna.")
    web_env = services["web"]["environment"]
    require("MONGO_INITDB_ROOT_PASSWORD" not in web_env and "MONGO_ROOT_PASSWORD" not in web_env,
            "Web no debe recibir credenciales del administrador MongoDB.")
    require(services["web"]["depends_on"]["mongo"]["condition"] == "service_healthy",
            "Web debe esperar la salud de MongoDB.")
    require("@sha256:" in services["mongo"]["image"], "Falta digest de MongoDB.")
    require("@sha256:" in (project / "Dockerfile").read_text(encoding="utf-8"), "Falta digest de Python.")
    mounts = services["mongo"]["volumes"]
    require(any(mount["type"] == "volume" and mount["target"] == "/data/db" for mount in mounts),
            "Falta persistencia MongoDB.")
    check_oracle_profile(project, environment)
    print("Compose válido: puertos, red interna, secretos, persistencia e imágenes comprobados.")


if __name__ == "__main__":
    main()
