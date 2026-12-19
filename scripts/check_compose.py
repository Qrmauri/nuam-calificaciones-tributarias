"""Valida el modelo de Compose sin motor Docker ni credenciales reales.

No imprime el modelo expandido porque en uso normal podría contener secretos.
"""

import argparse
import json
import os
import secrets
import subprocess
from pathlib import Path


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main(oracle_local=False, totp=False):
    project = Path(__file__).resolve().parent.parent
    environment = os.environ.copy()
    for key in ("DJANGO_SECRET_KEY", "MONGO_ROOT_PASSWORD", "MONGO_APP_PASSWORD", "ORACLE_LOCAL_PASSWORD", "ORACLE_ADMIN_PASSWORD"):
        environment[key] = secrets.token_urlsafe(48)
    command = ["docker", "compose", "--env-file", ".env.example", "-f", "compose.yaml"]
    if oracle_local:
        command += ["-f", "compose.oracle.yaml", "--profile", "oracle-local", "--profile", "oracle-tests"]
    if totp:
        command += ["-f", "compose.totp.yaml"]
    command += ["config", "--format", "json"]
    # No leer el .env privado del desarrollador, ni mostrar credenciales interpoladas.
    result = subprocess.run(
        command,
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
    expected = {"web", "mongo", "oracle", "oracle-tests"} if oracle_local else {"web", "mongo"}
    require(set(services) == expected, "Servicios inesperados en Compose.")
    require(not services["mongo"].get("ports"), "MongoDB no debe publicar puertos.")
    ports = services["web"].get("ports", [])
    require(bool(ports), "Falta el puerto web local.")
    require(all(port.get("host_ip") == "127.0.0.1" for port in ports), "Web debe limitarse a loopback.")
    require(model["networks"]["datos"]["internal"], "La red de datos debe ser interna.")
    require(set(services["mongo"]["networks"]) == {"datos"}, "MongoDB debe permanecer en red interna.")
    web_env = services["web"]["environment"]
    if totp:
        require(web_env.get("TOTP_KEY_FILE") == "/run/secrets/totp_key", "Falta la ruta del secreto TOTP.")
        require(any(s.get("source") == "totp_key" for s in services["web"].get("secrets", [])),
                "Falta el montaje del secreto TOTP en web.")
        for name, service in services.items():
            if name != "web":
                require(not service.get("secrets"), "La clave TOTP solo pertenece a web.")
    require("MONGO_INITDB_ROOT_PASSWORD" not in web_env and "MONGO_ROOT_PASSWORD" not in web_env,
            "Web no debe recibir credenciales del administrador MongoDB.")
    require(services["web"]["depends_on"]["mongo"]["condition"] == "service_healthy",
            "Web debe esperar la salud de MongoDB.")
    require("@sha256:" in services["mongo"]["image"], "Falta digest de MongoDB.")
    require("@sha256:" in (project / "Dockerfile").read_text(encoding="utf-8"), "Falta digest de Python.")
    mounts = services["mongo"]["volumes"]
    require(any(mount["type"] == "volume" and mount["target"] == "/data/db" for mount in mounts),
            "Falta persistencia MongoDB.")
    if oracle_local:
        require(not services["oracle"].get("ports"), "Oracle no debe publicar puertos.")
        require(not services["oracle-tests"].get("ports"), "El runner no debe publicar puertos.")
        require(set(services["oracle"]["networks"]) == {"datos"}, "Oracle debe estar en red interna.")
        require("@sha256:" in services["oracle"]["image"], "Falta digest de Oracle.")
        require(web_env["ORACLE_USER"].lower() not in {"sys", "system"}, "La web requiere un usuario propio.")
        require(web_env["ORACLE_PASSWORD"] != environment["ORACLE_ADMIN_PASSWORD"], "La web no debe recibir la clave administrativa.")
        require("ORACLE_ADMIN_PASSWORD" not in web_env, "La clave administrativa no pertenece a la web.")
        require(any(m["type"] == "volume" and m["target"] == "/opt/oracle/oradata" for m in services["oracle"]["volumes"]),
                "Falta persistencia Oracle.")
    print("Compose válido: puertos, red interna, secretos, persistencia e imágenes comprobados.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle-local", action="store_true")
    parser.add_argument("--totp", action="store_true")
    args = parser.parse_args()
    main(args.oracle_local, args.totp)
