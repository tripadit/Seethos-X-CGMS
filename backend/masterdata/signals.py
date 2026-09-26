import logging
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.core.cache import cache
from .models import Category, Department, Ward

logger = logging.getLogger(__name__)

MASTERDATA_CACHE_KEYS = [
    'cgms_cache_categories_list',
    'cgms_cache_departments_list',
    'cgms_cache_public_config',
]

@receiver([post_save, post_delete], sender=Category)
@receiver([post_save, post_delete], sender=Department)
@receiver([post_save, post_delete], sender=Ward)
def invalidate_masterdata_cache(sender, **kwargs):
    """
    Automatically invalidates read-mostly cached data in Redis when any
    Category, Department, or Ward is created, updated, or deleted.
    """
    for key in MASTERDATA_CACHE_KEYS:
        cache.delete(key)
    logger.info("[Cache Invalidation] Cleared masterdata Redis cache keys after model mutation.")
