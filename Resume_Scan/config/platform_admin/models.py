"""
ResumeScan AI — Platform Admin Models
Dynamic Shopify-style configuration and platform feature flags.
"""
from django.db import models


class Setting(models.Model):
    """
    Key-value platform configuration store.
    Enables Super Admin to modify system behavior, email copy,
    and feature flags without code redeployment.
    """
    TYPE_CHOICES = [
        ('string', 'String'),
        ('boolean', 'Boolean'),
        ('integer', 'Integer'),
        ('json', 'JSON'),
    ]

    key = models.CharField(max_length=100, primary_key=True)
    value = models.TextField()
    description = models.CharField(max_length=500, blank=True)
    setting_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='string')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['key']

    def __str__(self):
        return f"{self.key} = {self.value[:40]}"

    @classmethod
    def get_val(cls, key, default=None):
        """Retrieve typed setting value with fallback."""
        try:
            item = cls.objects.get(key=key)
            if item.setting_type == 'boolean':
                return item.value.lower() in ('true', '1', 'yes')
            elif item.setting_type == 'integer':
                return int(item.value)
            return item.value
        except (cls.DoesNotExist, ValueError):
            return default

    @classmethod
    def set_val(cls, key, value, description='', setting_type='string'):
        """Store or update setting value."""
        obj, _ = cls.objects.update_or_create(
            key=key,
            defaults={
                'value': str(value),
                'description': description,
                'setting_type': setting_type
            }
        )
        return obj
