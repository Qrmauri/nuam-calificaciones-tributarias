"""Los nombres de archivo largos llevan la clase que permite cortarlos en cualquier punto."""

from pathlib import Path

from django.test import SimpleTestCase

RAIZ = Path(__file__).resolve().parent.parent


class NombreDeArchivoLargoTests(SimpleTestCase):
    def test_toda_plantilla_que_muestra_el_nombre_usa_la_clase(self):
        usos = 0
        for plantilla in RAIZ.glob("*/templates/**/*.html"):
            texto = plantilla.read_text(encoding="utf-8")
            total = texto.count("nombre_archivo }}")
            marcados = texto.count('class="nombre-archivo">{{ carga.nombre_archivo }}') + texto.count(
                'class="nombre-archivo">{{ item.carga.nombre_archivo }}')
            self.assertEqual(total, marcados, plantilla.name)
            usos += total
        self.assertEqual(usos, 5)

    def test_la_hoja_de_estilos_corta_el_nombre(self):
        css = (RAIZ / "static/css/integracion.css").read_text(encoding="utf-8")
        self.assertIn(".nombre-archivo { overflow-wrap: anywhere; }", css)
