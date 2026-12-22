"""Operaciones de migración que se pueden volver a ejecutar en Oracle.

Oracle confirma cada cambio de estructura por separado: si una migración se corta,
queda a medias y sin registrar. Al reintentarla, estas operaciones miran primero la
base y saltan lo que ya está hecho.
"""
from django.db import migrations


def existe(schema_editor, model, nombre):
    with schema_editor.connection.cursor() as cursor:
        actuales = schema_editor.connection.introspection.get_constraints(cursor, model._meta.db_table)
    return nombre.lower() in {actual.lower() for actual in actuales}


class QuitarRestriccion(migrations.RemoveConstraint):
    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if existe(schema_editor, from_state.apps.get_model(app_label, self.model_name), self.name):
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if not existe(schema_editor, to_state.apps.get_model(app_label, self.model_name), self.name):
            super().database_backwards(app_label, schema_editor, from_state, to_state)


class CrearRestriccion(migrations.AddConstraint):
    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if not existe(schema_editor, to_state.apps.get_model(app_label, self.model_name), self.constraint.name):
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if existe(schema_editor, from_state.apps.get_model(app_label, self.model_name), self.constraint.name):
            super().database_backwards(app_label, schema_editor, from_state, to_state)
