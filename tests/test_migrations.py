from django.apps import apps
from django.db.migrations.autodetector import MigrationAutodetector
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.state import ProjectState
from django.test import SimpleTestCase
from django.utils import translation


class MigrationTests(SimpleTestCase):
    def test_committed_migrations_match_models_without_accessing_a_database(self):
        # makemigrations también desactiva traducciones al comparar metadatos.
        with translation.override(None):
            loader = MigrationLoader(None, ignore_no_migrations=True)
            changes = MigrationAutodetector(
                loader.project_state(), ProjectState.from_apps(apps)
            ).changes(graph=loader.graph)
        self.assertEqual(changes, {})
