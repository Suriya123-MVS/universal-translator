"""
WSGI config for universal_translator project.
"""

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'universal_translator.settings')

application = get_wsgi_application()
