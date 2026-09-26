import sys
import logging
from django.apps import AppConfig
from django.conf import settings

logger = logging.getLogger(__name__)


class MasterdataConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'masterdata'

    def ready(self):
        # Surface a loud startup notice if placeholder ward boundaries are active
        if getattr(settings, 'WARDS_ARE_PLACEHOLDER', True):
            banner = (
                "\n" + "=" * 76 + "\n"
                "⚠️  [CGMS WARNING] WARDS_ARE_PLACEHOLDER IS ACTIVE!\n"
                "The currently active 6 municipal ward boundaries are illustrative bounding\n"
                "boxes, NOT official Budhanilkantha Municipality survey boundaries.\n"
                "Import real GIS polygons with: python manage.py import_ward_boundaries <file.geojson>\n"
                + "=" * 76 + "\n"
            )
            if any(cmd in sys.argv for cmd in ['runserver', 'gunicorn', 'uvicorn']):
                print(banner, file=sys.stderr)
            logger.warning("WARDS_ARE_PLACEHOLDER is Active. Illustrative bounding boxes in use.")

        # Register cache invalidation signals
        import masterdata.signals
