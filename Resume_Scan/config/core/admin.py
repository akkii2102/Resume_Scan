from django.contrib import admin
from .models import Client, User, AdminUser


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ('company_name', 'plan', 'status', 'resumes_scanned_this_month', 'created_at')
    list_filter = ('status', 'plan')
    search_fields = ('company_name',)
    readonly_fields = ('created_at', 'updated_at')


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('email', 'first_name', 'last_name', 'client', 'role', 'is_active')
    list_filter = ('role', 'is_active', 'client')
    search_fields = ('email', 'first_name', 'last_name')


@admin.register(AdminUser)
class AdminUserAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'is_superadmin', 'created_at')
    search_fields = ('name', 'email')
