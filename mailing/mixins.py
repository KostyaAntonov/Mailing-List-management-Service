from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied


class OwnerRequiredMixin(LoginRequiredMixin):
    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if self.request.user != obj.owner and not self.request.user.groups.filter(name='managers').exists():
            raise PermissionDenied('У вас нет прав для этого действия.')
        return obj

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.user.groups.filter(name='managers').exists():
            return qs
        return qs.filter(owner=self.request.user)


class ManagerRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.groups.filter(name='managers').exists():
            raise PermissionDenied('Доступ разрешён только менеджерам.')
        return super().dispatch(request, *args, **kwargs)
