"""
ResumeScan AI — Config Package Init
Loads Celery app if installed.
"""
try:
    from .celery import app as celery_app
    __all__ = ('celery_app',)
except ImportError:
    pass
