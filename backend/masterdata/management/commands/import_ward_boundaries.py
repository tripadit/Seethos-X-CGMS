import re
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.contrib.gis.gdal import DataSource, GDALException
from django.contrib.gis.geos import GEOSGeometry, Polygon, MultiPolygon
from masterdata.models import Ward

class Command(BaseCommand):
    help = (
        "Import real municipal ward boundaries from a GeoJSON, ESRI Shapefile, "
        "or KML file into the Ward model via GeoDjango/GDAL. Matches each feature "
        "to a Ward by number or name (or creates a new Ward if none exists)."
    )

    def add_arguments(self, parser):
        default_geojson = Path(__file__).resolve().parent.parent.parent / 'data' / 'budhanilkantha_wards.geojson'
        parser.add_argument(
            'file_path',
            type=str,
            nargs='?',
            default=str(default_geojson),
            help="Path to the GeoJSON, Shapefile (.shp), or GeoPackage file containing ward boundaries."
        )
        parser.add_argument(
            '--name-field',
            dest='name_field',
            type=str,
            default=None,
            help="Feature attribute name for the Ward name (e.g. 'NAME', 'ward_name'). Auto-detected if omitted."
        )
        parser.add_argument(
            '--number-field',
            dest='number_field',
            type=str,
            default=None,
            help="Feature attribute name for the Ward number (e.g. 'WARD_NO', 'ward_num'). Auto-detected if omitted."
        )
        parser.add_argument(
            '--municipality',
            dest='municipality',
            type=str,
            default='Budhanilkantha Municipality',
            help="Municipality name to assign to imported wards (default: 'Budhanilkantha Municipality')."
        )
        parser.add_argument(
            '--clear-existing',
            action='store_true',
            dest='clear_existing',
            default=False,
            help="Delete all existing Ward records before importing."
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            dest='dry_run',
            default=False,
            help="Validate geometries and print what would be imported without saving to the database."
        )

    def handle(self, *args, **options):
        file_path = options['file_path']
        name_field = options['name_field']
        number_field = options['number_field']
        municipality = options['municipality']
        clear_existing = options['clear_existing']
        dry_run = options['dry_run']

        path = Path(file_path).resolve()
        if not path.exists():
            raise CommandError(f"File not found: {path}")

        self.stdout.write(f"Loading boundary layer from: {path}")

        try:
            ds = DataSource(str(path))
        except GDALException as e:
            raise CommandError(f"Failed to open GIS dataset with GDAL: {e}")

        if len(ds) == 0:
            raise CommandError("No vector layers found in dataset.")

        layer = ds[0]
        self.stdout.write(
            f"Layer: '{layer.name}' with {len(layer)} features. Fields: {layer.fields}"
        )

        # Detect candidate fields if not explicitly passed
        candidate_name_fields = [name_field] if name_field else [
            'name', 'NAME', 'ward_name', 'WARD_NAME', 'WardName', 'ward', 'Ward'
        ]
        candidate_number_fields = [number_field] if number_field else [
            'ward_no', 'WARD_NO', 'ward_num', 'WARD_NUM', 'number', 'NUMBER',
            'ward', 'WARD', 'id', 'ID', 'Ward_No', 'WardNo'
        ]

        actual_name_field = None
        for f in candidate_name_fields:
            if f and f in layer.fields:
                actual_name_field = f
                break

        actual_number_field = None
        for f in candidate_number_fields:
            if f and f in layer.fields:
                actual_number_field = f
                break

        self.stdout.write(
            f"Attribute mapping: name='{actual_name_field}', number='{actual_number_field}'"
        )

        if clear_existing and not dry_run:
            deleted_count, _ = Ward.objects.all().delete()
            self.stdout.write(self.style.WARNING(f"Cleared {deleted_count} existing Ward records."))

        created_count = 0
        updated_count = 0
        skipped_count = 0

        for index, feature in enumerate(layer, start=1):
            raw_geom = feature.geom
            if raw_geom is None or raw_geom.empty:
                self.stdout.write(self.style.WARNING(f"Feature #{index}: Empty geometry. Skipping."))
                skipped_count += 1
                continue

            geos_geom = raw_geom.geos

            # Transform to WGS84 (SRID 4326) if necessary
            if geos_geom.srid and geos_geom.srid != 4326:
                geos_geom.transform(4326)
            elif not geos_geom.srid:
                geos_geom.srid = 4326

            # Ensure geometry is a valid Polygon
            polygon = None
            if isinstance(geos_geom, Polygon):
                polygon = geos_geom
            elif isinstance(geos_geom, MultiPolygon):
                if len(geos_geom) == 1:
                    polygon = geos_geom[0]
                else:
                    # Select largest polygon component by area
                    polygon = max(geos_geom, key=lambda p: p.area)
                    self.stdout.write(
                        self.style.NOTICE(
                            f"Feature #{index}: MultiPolygon reduced to largest component polygon."
                        )
                    )
            else:
                self.stdout.write(
                    self.style.WARNING(
                        f"Feature #{index}: Incompatible geometry type {geos_geom.geom_type}. Skipping."
                    )
                )
                skipped_count += 1
                continue

            # Extract Ward Number
            ward_num = None
            if actual_number_field and feature.get(actual_number_field) is not None:
                val = feature.get(actual_number_field)
                try:
                    ward_num = int(val)
                except (ValueError, TypeError):
                    match = re.search(r'\d+', str(val))
                    if match:
                        ward_num = int(match.group(0))

            # Extract Ward Name
            ward_name = None
            if actual_name_field and feature.get(actual_name_field) is not None:
                ward_name = str(feature.get(actual_name_field)).strip()

            # Fallbacks if name or number missing
            if not ward_name and ward_num:
                ward_name = f"Ward {ward_num}"
            elif not ward_name:
                ward_name = f"Ward {index}"

            if not ward_num:
                # Try extracting digits from name (e.g. "Ward 3" or "3")
                match = re.search(r'\d+', ward_name)
                if match:
                    ward_num = int(match.group(0))
                else:
                    ward_num = index

            if dry_run:
                self.stdout.write(
                    f"[DRY-RUN] Feature #{index}: Ward {ward_num} ('{ward_name}') - "
                    f"Vertices: {len(polygon.coords[0])}, Area: {polygon.area:.6f}"
                )
                continue

            # Upsert into Ward table
            # 1. Match by number
            ward_obj = Ward.objects.filter(number=ward_num).first()
            # 2. Or match by name if not found by number
            if not ward_obj and ward_name:
                ward_obj = Ward.objects.filter(name__iexact=ward_name).first()

            if ward_obj:
                ward_obj.boundary = polygon
                ward_obj.name = ward_name
                ward_obj.municipality_name = municipality
                ward_obj.save()
                updated_count += 1
                self.stdout.write(
                    self.style.SUCCESS(f"Updated Ward #{ward_obj.number} ('{ward_obj.name}')")
                )
            else:
                ward_obj = Ward.objects.create(
                    number=ward_num,
                    name=ward_name,
                    municipality_name=municipality,
                    boundary=polygon
                )
                created_count += 1
                self.stdout.write(
                    self.style.SUCCESS(f"Created Ward #{ward_obj.number} ('{ward_obj.name}')")
                )

        if dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Dry run complete. Validated {len(layer)} features without modifying database."
                )
            )
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Import complete! Created: {created_count}, Updated: {updated_count}, Skipped: {skipped_count}."
                )
            )
