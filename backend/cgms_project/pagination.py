from rest_framework.pagination import PageNumberPagination

class StandardResultsSetPagination(PageNumberPagination):
    """
    Standard pagination for all list endpoints.
    Allows clients to override page_size up to a maximum limit of 100 items.
    """
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100
