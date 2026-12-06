"""Consistent API exception response formatting."""
from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    """Wrap DRF error responses in a uniform JSON envelope."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    details = response.data
    if isinstance(details, dict) and 'detail' in details and len(details) == 1:
        message = str(details['detail'])
    else:
        message = 'Request failed.'

    code = getattr(exc, 'default_code', 'error')
    response.data = {
        'success': False,
        'error': {
            'code': str(code),
            'message': message,
            'details': details,
        },
    }
    return response

