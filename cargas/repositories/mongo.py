"""Informes CSV por corredor. Nunca acepta filtros MongoDB de una petición."""
from uuid import UUID

from bson import BSON
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from pymongo import MongoClient

from cuentas.access import Accion, contexto_de_sesion, corredor_de_sesion


class MongoValidationReportRepository:
    def __init__(self):
        config = settings.MONGO
        if not all(config[key] for key in ("HOST", "DATABASE", "USER", "PASSWORD")):
            raise ImproperlyConfigured("Configuración MongoDB incompleta.")
        self._client = MongoClient(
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
        self._database = self._client[config["DATABASE"]]

    def _filtro(self, request, carga_id, *, escritura=False):
        contexto_de_sesion(request).exigir(Accion.CARGAR if escritura else Accion.CONSULTAR)
        corredor_id = corredor_de_sesion(request)
        try:
            carga_id = str(UUID(str(carga_id)))
        except (ValueError, TypeError, AttributeError) as error:
            raise ValidationError("Identificador de carga no válido.") from error
        return {"corredor_id": corredor_id, "carga_id": carga_id}

    def guardar(self, request, carga_id, validacion):
        filtro = self._filtro(request, carga_id, escritura=True)
        document = {"_id": filtro["carga_id"], **filtro, "validacion": validacion, "resultados": {}}
        # Margen bajo el máximo BSON de 16 MiB; el CSV tiene además su propio límite.
        if len(BSON.encode(document)) > 12 * 1024 * 1024:
            raise ValidationError("El informe supera el límite técnico permitido.")
        collection = self._database["informes_validacion"]
        collection.create_index([("corredor_id", 1), ("carga_id", 1)], unique=True)
        collection.insert_one(document)

    def obtener(self, request, carga_id):
        return self._database["informes_validacion"].find_one(self._filtro(request, carga_id))

    def registrar_resultado(self, request, carga_id, fila, resultado):
        filtro = self._filtro(request, carga_id, escritura=True)
        if type(fila) is not int or not 2 <= fila <= 501:
            raise ValidationError("Número de fila no válido.")
        update = self._database["informes_validacion"].update_one(
            filtro, {"$set": {f"resultados.{fila}": resultado}}, upsert=False,
        )
        if update.matched_count != 1:
            raise ValidationError("El informe de esta carga no está disponible.")

    def check_connection(self):
        self._database.command("ping")

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
