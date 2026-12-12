"""Reúne solo las guías públicas elegidas; nunca recorre el proyecto completo."""

from pathlib import Path
import subprocess


PROJECT_DIR = Path(__file__).resolve().parent.parent
GUIDES = (
    "AGENTS.md",
    "docs/CONTEXTO_COMPARTIDO.md",
    "README.md",
    "ADMINISTRACION.md",
    "COLABORACION.md",
)
OUTPUT = ".contexto-ia/CONTEXTO_PARA_IA.md"


def project_path(root, relative):
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Una ruta del paquete apunta fuera del proyecto.")
    if target != root / relative:
        raise ValueError("Las rutas del paquete no pueden redirigirse mediante enlaces.")
    return target


def git_context(root):
    def git(*args):
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True, text=True, encoding="utf-8", check=True,
            timeout=10,
        ).stdout.strip()

    try:
        # Una copia ZIP dentro de otro repositorio no debe heredar su commit.
        if Path(git("rev-parse", "--show-toplevel")).resolve() != root:
            return "Sin metadatos Git propios (por ejemplo, copia ZIP)."
        commit = git("rev-parse", "HEAD")
        branch = git("branch", "--show-current") or "HEAD separado"
        dirty = bool(git("status", "--porcelain"))
    except (OSError, subprocess.SubprocessError):
        return "Sin metadatos Git disponibles (por ejemplo, copia ZIP)."
    state = "con cambios locales" if dirty else "sin cambios locales"
    return f"Rama: `{branch}`. Commit: `{commit}`. Estado: {state}."


def export_context(root):
    root = Path(root).resolve()
    sections = [
        "# Contexto para trabajar con otra IA\n\n"
        "Generado desde una lista fija de cinco guías. No incluye código de la "
        "aplicación ni chats. Las rutas y enlaces pertenecen al repositorio "
        "original. Regenerar después de actualizarlo.\n\n"
        + git_context(root)
    ]
    for relative in GUIDES:
        content = project_path(root, relative).read_text(encoding="utf-8-sig")
        sections.append(f"## Archivo: {relative}\n\n{content.strip()}")

    target = project_path(root, OUTPUT)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n\n---\n\n".join(sections) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    try:
        export_context(PROJECT_DIR)
    except (OSError, ValueError) as error:
        raise SystemExit(f"No se pudo generar el paquete: {error}") from error
    print(f"Contexto generado: {OUTPUT}")
    print("Revisa el archivo antes de adjuntarlo a tu IA.")
