from django.http import JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


def index(request):
    """Корневая страница: пока нет React, показываем ссылки на API."""
    return JsonResponse(
        {
            "service": "MAI Space API",
            "status": "ok",
            "health": "/api/health/",
            "rooms": "/api/rooms/",
            "admin": "/admin/",
        }
    )


@api_view(["GET"])                
@permission_classes([AllowAny])   
def health(request):
    return Response({"status": "ok"})