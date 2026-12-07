from rest_framework.permissions import BasePermission


class IsJournalOwner(BasePermission):
    """Hanya mengizinkan pengguna login yang merupakan pemilik catatan jurnal."""

    message = "Hanya pemilik catatan jurnal yang dapat mengakses atau mengubah data ini."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        return obj.owner_id == request.user.id
