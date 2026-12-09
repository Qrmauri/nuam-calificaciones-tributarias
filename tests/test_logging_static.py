from config import settings  # configuración real, no la de pruebas
from django.test import SimpleTestCase


class ProductionSettingsTests(SimpleTestCase):
    def test_request_errors_reach_console(self):
        logger = settings.LOGGING["loggers"]["django.request"]
        self.assertIn("console", logger["handlers"])
        self.assertEqual(logger["level"], "ERROR")

    def test_static_files_served_by_whitenoise(self):
        self.assertEqual(settings.MIDDLEWARE[1], "whitenoise.middleware.WhiteNoiseMiddleware")
        self.assertTrue(str(settings.STATIC_ROOT).endswith("staticfiles"))
