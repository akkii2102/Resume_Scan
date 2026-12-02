from django.contrib import admin
from .models import Setting


@admin.register(Setting)
class SettingAdmin(admin.ModelAdmin):
    list_display = ('key', 'value_preview', 'setting_type', 'updated_at')
    search_fields = ('key', 'description')

    def value_preview(self, obj):
        return obj.value[:50] + ('...' if len(obj.value) > 50 else '')
