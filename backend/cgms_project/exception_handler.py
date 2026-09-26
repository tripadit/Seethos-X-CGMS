import logging
from django.conf import settings
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status

logger = logging.getLogger(__name__)

def custom_exception_handler(exc, context):
    """
    Custom DRF exception handler ensuring no internal stack traces or internal implementation
    details are ever leaked to external API clients when DEBUG=False.
    """
    response = exception_handler(exc, context)

    if response is None:
        # Unhandled 500 error
        view = context.get('view')
        view_name = view.__class__.__name__ if view else 'UnknownView'
        request = context.get('request')
        path = request.path if request else 'UnknownPath'
        logger.error(f"[Unhandled Server Error] View: {view_name} | Path: {path} | Error: {str(exc)}", exc_info=exc)

        if not getattr(settings, 'DEBUG', False):
            return Response(
                {
                    'error': {
                        'code': 'INTERNAL_SERVER_ERROR',
                        'message': 'An unexpected server error occurred. Please contact municipal system administration.'
                    }
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        # In DEBUG mode, return DRF standard response or detail
        return Response(
            {
                'error': {
                    'code': 'INTERNAL_SERVER_ERROR',
                    'message': str(exc)
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    return response
