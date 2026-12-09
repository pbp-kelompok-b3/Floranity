from django.http import HttpRequest
from rest_framework.permissions import BasePermission, SAFE_METHODS

class IsPostOwnerOrReadOnly(BasePermission):
    def has_permission(self, request: HttpRequest, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if not request.user.is_authenticated:
            return False 

        return(
            request.method in ("PUT", "PATCH")
            and obj.author == request.user
        )

class IsCommentOwnerOrReadOnly(BasePermission):
    def has_permission(self, request: HttpRequest, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if not request.user.is_authenticated:
            return False 

        return(
            request.method in ("PUT", "PATCH")
            and obj.user == request.user
        )
