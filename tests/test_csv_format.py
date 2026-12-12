import csv
from hashlib import sha256
import io

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from cargas.csv_format import MAX_BYTES, celda_segura, encabezados, leer_csv, plantilla


def fila_csv(tipo="FACTORES", **cambios):
    prefijo = "f" if tipo == "FACTORES" else "m"
    row = {campo: "" for campo in encabezados(tipo)}
    row.update(ejercicio="2026", mercado="ACC", instrumento="FICTICIO-CSV", fecha_pago="08-12-2026",
               secuencia="1", numero_dividendo="0", tipo_sociedad="A", valor_historico="100",
               descripcion="Ejemplo ficticio; revisión CSV", acogido_isfut="0", factor_actualizacion="0")
    row.update({f"{prefijo}{n}": "0" for n in range(8, 34)})
    row.update({f"{prefijo}8": "0.6" if tipo == "FACTORES" else "60",
                f"{prefijo}9": "0.4" if tipo == "FACTORES" else "40",
                f"{prefijo}25": "0.2" if tipo == "FACTORES" else "20"})
    return {**row, **cambios}


def archivo_csv(*filas, tipo="FACTORES"):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=encabezados(tipo), delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(filas)
    return output.getvalue().encode("utf-8-sig")


class CsvFormatTests(SimpleTestCase):
    def test_factors_template_encoding_quoting_and_hash(self):
        content = archivo_csv(fila_csv(descripcion="Pago O'Connor; <QA>\nSegunda línea"))
        report = leer_csv(content, "FACTORES")
        self.assertEqual(report["hash_archivo"], sha256(content).hexdigest())
        row = report["filas"][0]
        self.assertEqual(row["fila"], 2)
        self.assertEqual(row["validacion"], "VALIDA")
        self.assertEqual(row["limpio"]["datos"]["fecha_pago"], "2026-12-08")
        self.assertEqual(row["limpio"]["factores"]["8"], "0.60000000")
        self.assertIn("<QA>", row["limpio"]["datos"]["descripcion"])
        self.assertIsNone(row["limpio"]["base"])

    def test_amounts_reuse_same_calculation_as_manual_entry(self):
        report = leer_csv(archivo_csv(fila_csv("MONTOS"), tipo="MONTOS"), "MONTOS")
        row = report["filas"][0]
        self.assertEqual(row["validacion"], "VALIDA", row["errores"])
        self.assertEqual(row["limpio"]["base"], "100")
        self.assertEqual(row["limpio"]["factores"]["25"], "0.20000000")

    def test_invalid_rows_do_not_reject_valid_rows(self):
        report = leer_csv(archivo_csv(fila_csv(f8="ABC"), fila_csv(instrumento="OTRO")), "FACTORES")
        self.assertEqual([x["validacion"] for x in report["filas"]], ["RECHAZADA", "VALIDA"])
        self.assertEqual(report["filas"][0]["errores"][0]["campo"], "f8")

    def test_first_valid_duplicate_wins_after_invalid_row(self):
        report = leer_csv(archivo_csv(fila_csv(f8="ABC"), fila_csv(), fila_csv()), "FACTORES")
        self.assertEqual([x["validacion"] for x in report["filas"]], ["RECHAZADA", "VALIDA", "RECHAZADA"])
        self.assertEqual(report["filas"][2]["errores"][0]["campo"], "llave")

    def test_zero_base_rounding_excess_and_nonempty_pending_are_rejected(self):
        for tipo, cambios in (("MONTOS", {"m8": "0", "m9": "0"}), ("FACTORES", {"f34": "0"}),
                              ("FACTORES", {"f8": "0.60000001"}), ("FACTORES", {"f8": "0.123456789"})):
            with self.subTest(tipo=tipo, cambios=cambios):
                report = leer_csv(archivo_csv(fila_csv(tipo, **cambios), tipo=tipo), tipo)
                self.assertEqual(report["filas"][0]["validacion"], "RECHAZADA")

    def test_sum_error_is_reported_for_the_row_without_internal_names(self):
        row = leer_csv(archivo_csv(fila_csv(f8="0.60000001")), "FACTORES")["filas"][0]
        self.assertEqual([error["campo"] for error in row["errores"]], ["fila"])
        self.assertIn("1.00000001", row["errores"][0]["motivo"])

    def test_strict_date_boolean_society_sequence_and_numbers(self):
        for cambios in ({"fecha_pago": "2026-12-08"}, {"fecha_pago": "31-02-2026"}, {"tipo_sociedad": "B"},
                        {"secuencia": "1.0"}, {"secuencia": "10000000000"}, {"secuencia": "-1"},
                        {"acogido_isfut": "false"}, {"ejercicio": "02026"}, {"f8": "0,6"}, {"f8": "6e-1"}):
            with self.subTest(cambios=cambios):
                row = leer_csv(archivo_csv(fila_csv(**cambios)), "FACTORES")["filas"][0]
                self.assertEqual(row["validacion"], "RECHAZADA")

    def test_headers_order_duplicates_and_corredor_column_are_rejected(self):
        original = archivo_csv(fila_csv()).decode("utf-8-sig")
        for bad in (original.replace("ejercicio;mercado", "mercado;ejercicio", 1),
                    original.replace("ejercicio;mercado", "ejercicio;ejercicio", 1),
                    original.replace("ejercicio;mercado", "corredor;mercado", 1), original.replace(";", ",")):
            with self.assertRaises(ValidationError):
                leer_csv(bad.encode(), "FACTORES")

    def test_malformed_csv_empty_wrong_encoding_and_size_are_rejected(self):
        for content in (b"", b"x" * (MAX_BYTES + 1), b"\xff\xff", b"a\x00b", plantilla("FACTORES").encode()):
            with self.assertRaises(ValidationError):
                leer_csv(content, "FACTORES")
        content = (plantilla("FACTORES") + '"comilla sin cerrar').encode()
        with self.assertRaises(ValidationError):
            leer_csv(content, "FACTORES")

    def test_wrong_column_count_is_a_row_error_and_excess_rows_is_file_error(self):
        content = archivo_csv(fila_csv()) + b"celda;extra\r\n"
        report = leer_csv(content, "FACTORES")
        self.assertEqual(report["filas"][1]["errores"][0]["campo"], "fila")
        with self.assertRaises(ValidationError):
            leer_csv(archivo_csv(*[fila_csv(secuencia=str(n)) for n in range(501)]), "FACTORES")

    def test_template_is_exact_and_allows_bom(self):
        self.assertEqual(plantilla("MONTOS").lstrip("\ufeff").strip(), ";".join(encabezados("MONTOS")))
        with self.assertRaises(ValidationError):
            encabezados("OTRO")

    def test_download_cells_do_not_execute_spreadsheet_formulas(self):
        for value in ("=SUM(1)", "+cmd", "-cmd", "@SUM(1)", "  =1", "\t=1", "\r1", "\n1"):
            self.assertTrue(celda_segura(value).startswith("'"))
        self.assertEqual(celda_segura("Pago O'Connor <QA>"), "Pago O'Connor <QA>")
