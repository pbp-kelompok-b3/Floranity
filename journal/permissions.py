from rest_framework.permissions import BasePermission


class IsJournalOwner(BasePermission):
    """Hanya mengizinkan pengguna login aktif yang merupakan pemilik catatan jurnal."""

    message = "Hanya pemilik catatan jurnal yang dapat mengakses atau mengubah data ini."

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and user.is_active)

    def has_object_permission(self, request, view, obj):
        user = getattr(request, "user", None)
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and getattr(obj, "owner_id", None) == user.id
        )
