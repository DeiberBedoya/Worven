from django.contrib.admin.apps import AdminConfig
from django.contrib.admin.sites import AdminSite


class WorvenAdminSite(AdminSite):
    """El panel /admin/ solo lo usa quien tenga rol=admin (los clientes quedan fuera)."""

    def has_permission(self, request):
        user = request.user
        return bool(user.is_active and user.is_authenticated and getattr(user, 'rol', None) == 'admin')


class WorvenAdminConfig(AdminConfig):
    default_site = 'core.admin_site.WorvenAdminSite'
