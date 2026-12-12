"""El paquete para otros chats no debe incluir archivos privados del equipo."""

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scripts.exportar_contexto_ia import GUIDES, OUTPUT, export_context, project_path


class ContextExportTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve()
        for relative in GUIDES:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"Guía pública: {relative}", encoding="utf-8")

    def test_export_uses_only_public_allowlist(self):
        for relative in (".env", ".secrets/usuarios.json", "codigo_privado.py"):
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("SECRETO_QUE_NO_DEBE_COMPARTIRSE", encoding="utf-8")
        packet = export_context(self.root).read_text(encoding="utf-8")
        self.assertEqual(packet.count("## Archivo:"), len(GUIDES))
        self.assertIn("Guía pública: AGENTS.md", packet)
        self.assertNotIn("SECRETO_QUE_NO_DEBE_COMPARTIRSE", packet)
        self.assertNotIn(str(self.root), packet)

    def test_missing_guide_does_not_replace_existing_packet(self):
        export_context(self.root)
        packet = self.root / OUTPUT
        previous = packet.read_bytes()
        (self.root / GUIDES[-1]).unlink()
        with self.assertRaises(FileNotFoundError):
            export_context(self.root)
        self.assertEqual(packet.read_bytes(), previous)

    def test_rejects_path_outside_project(self):
        with self.assertRaises(ValueError):
            project_path(self.root, "../archivo_privado.txt")

    def test_zip_copy_does_not_inherit_parent_repository(self):
        # No hace falta Git ni un repositorio real para simular este resultado.
        from unittest.mock import patch

        parent_git = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=str(self.root.parent), stderr=""
        )
        with patch("scripts.exportar_contexto_ia.subprocess.run", return_value=parent_git):
            packet = export_context(self.root).read_text(encoding="utf-8")
        self.assertIn("Sin metadatos Git propios", packet)
        self.assertNotIn("Commit:", packet)
