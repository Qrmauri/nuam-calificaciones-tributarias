"""Frontera PyMongo para informes de validación. Fase 1: conexión únicamente.

No recibe consultas ni credenciales de peticiones. Las operaciones de informes
se implementarán en otra fase, exigiendo corredor desde la sesión autorizada.

MongoClient mantiene su propio pool y es seguro entre hilos: en las vistas se
debe usar ``MongoValidationReportRepository.shared()``, que reutiliza un único
cliente por proceso. Crear un cliente por petición abre conexiones nuevas cada vez.
"""

import threading

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from pymongo import MongoClient

_shared_client = None
_shared_lock = threading.Lock()


def _create_client():
    config = settings.MONGO
    if not all(config[key] for key in ("HOST", "DATABASE", "USER", "PASSWORD")):
        raise ImproperlyConfigured("Configuración MongoDB incompleta.")
    return MongoClient(
        host=config["HOST"],
        port=config["PORT"],
        username=config["USER"],
        password=config["PASSWORD"],
        authSource=config["DATABASE"],
        serverSelectionTimeoutMS=config["TIMEOUT_MS"],
        connectTimeoutMS=config["TIMEOUT_MS"],
        socketTimeoutMS=config["TIMEOUT_MS"],
        appname="nuam-validaciones",
        connect=False,
    )


def get_shared_client():
    """Cliente único por proceso, creado bajo demanda (después del fork de gunicorn)."""
    global _shared_client
    if _shared_client is None:
        with _shared_lock:
            if _shared_client is None:
                _shared_client = _create_client()
    return _shared_client


def close_shared_client():
    global _shared_client
    with _shared_lock:
        if _shared_client is not None:
            _shared_client.close()
            _shared_client = None


class MongoValidationReportRepository:
    def __init__(self, client=None):
        # Sin cliente: crea uno propio y lo cierra al salir (uso puntual, p. ej. comandos).
        self._owns_client = client is None
        self._client = _create_client() if client is None else client
        self._database = self._client[settings.MONGO["DATABASE"]]

    @classmethod
    def shared(cls):
        return cls(client=get_shared_client())

    def check_connection(self):
        self._database.command("ping")

    def close(self):
        # Nunca cerrar el cliente compartido desde un repositorio.
        if self._owns_client:
            self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


class InformeCargaRepository:
    """Informes de validación de cargas CSV en MongoDB.

    Toda lectura exige corredor_id además del id de la carga: aunque alguien
    adivine un id, no obtiene el informe de otro corredor.
    """

    COLECCION = "informes_carga"

    def __init__(self, client=None):
        cliente = client or get_shared_client()
        self._coleccion = cliente[settings.MONGO["DATABASE"]][self.COLECCION]

    def guardar(self, carga_id, corredor_id, informe):
        documento = {"_id": str(carga_id), "carga_id": carga_id, "corredor_id": corredor_id, **informe}
        self._coleccion.replace_one({"_id": documento["_id"]}, documento, upsert=True)

    def obtener(self, carga_id, corredor_id):
        return self._coleccion.find_one({"_id": str(carga_id), "corredor_id": corredor_id})

    def actualizar_resultados(self, carga_id, corredor_id, resultados):
        self._coleccion.update_one(
            {"_id": str(carga_id), "corredor_id": corredor_id}, {"$set": {"resultados": resultados}}
        )

    def eliminar(self, carga_id, corredor_id):
        self._coleccion.delete_one({"_id": str(carga_id), "corredor_id": corredor_id})


class InformeCargaEnMemoria:
    """Doble de pruebas con la misma interfaz; no se usa en producción."""

    def __init__(self):
        self.documentos = {}

    def guardar(self, carga_id, corredor_id, informe):
        self.documentos[str(carga_id)] = {"_id": str(carga_id), "carga_id": carga_id, "corredor_id": corredor_id, **informe}

    def obtener(self, carga_id, corredor_id):
        documento = self.documentos.get(str(carga_id))
        return documento if documento and documento["corredor_id"] == corredor_id else None

    def actualizar_resultados(self, carga_id, corredor_id, resultados):
        documento = self.obtener(carga_id, corredor_id)
        if documento:
            documento["resultados"] = resultados

    def eliminar(self, carga_id, corredor_id):
        if self.obtener(carga_id, corredor_id):
            del self.documentos[str(carga_id)]
