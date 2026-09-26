import io
import os
import logging
from PIL import Image, ImageOps
from django.core.files.uploadedfile import InMemoryUploadedFile
from rest_framework import exceptions

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_DIMENSION = 2048  # 2048px maximum width or height

def validate_and_process_image(uploaded_file, max_size_mb: int = 5, max_dimension: int = MAX_DIMENSION):
    """
    Validates and hardens uploaded image files:
    1. Checks file size does not exceed max_size_mb (default 5MB).
    2. Inspects real file content headers using Pillow (not relying on file extension).
    3. Re-encodes image server-side to strip all EXIF metadata and malicious payloads.
    4. Auto-orients image based on EXIF before stripping.
    5. Scales down if image dimensions exceed max_dimension.
    6. Returns a fresh, sanitized JPEG InMemoryUploadedFile.
    """
    if not uploaded_file:
        return None

    # 1. Size check
    max_bytes = max_size_mb * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise exceptions.ValidationError({
            'image': f"Image file size ({uploaded_file.size / (1024*1024):.1f}MB) exceeds the maximum allowed limit of {max_size_mb}MB."
        })

    # 2. Content & format verification
    try:
        # Read file into memory buffer
        img_buffer = io.BytesIO(uploaded_file.read())
        uploaded_file.seek(0)
        img = Image.open(img_buffer)
        real_format = img.format
    except Exception as e:
        logger.warning(f"[Image Validation Failed] Invalid or corrupt image file: {e}")
        raise exceptions.ValidationError({'image': "Invalid image file. Please upload a valid JPEG, PNG, or WEBP photo."})

    if real_format not in ALLOWED_IMAGE_FORMATS:
        raise exceptions.ValidationError({
            'image': f"Unsupported image format '{real_format}'. Only JPEG, PNG, and WEBP formats are accepted."
        })

    try:
        # Auto-orient based on EXIF tag before stripping
        img = ImageOps.exif_transpose(img)
    except Exception as e:
        logger.debug(f"Could not transpose EXIF orientation: {e}")

    # Convert to RGB (in case of RGBA, P, etc.)
    if img.mode != 'RGB':
        img = img.convert('RGB')

    # 3. Dimension constraint
    if img.width > max_dimension or img.height > max_dimension:
        img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

    # 4. Strip EXIF and re-encode to clean JPEG buffer
    output_buffer = io.BytesIO()
    img.save(output_buffer, format='JPEG', quality=85, optimize=True)
    output_buffer.seek(0)

    # Construct clean file name
    base_name = os.path.splitext(os.path.basename(uploaded_file.name))[0]
    safe_name = f"{base_name[:32]}_processed.jpg"

    return InMemoryUploadedFile(
        file=output_buffer,
        field_name=uploaded_file.field_name if hasattr(uploaded_file, 'field_name') else 'image',
        name=safe_name,
        content_type='image/jpeg',
        size=output_buffer.getbuffer().nbytes,
        charset=None
    )
