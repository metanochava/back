"""
URL configuration for dev project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include, re_path

from django.conf.urls.static import static
from django.conf import settings

from django_resaas.view import home

from django_resaas.saas.core.utils.autoload_urls import build_saas_urls
router, extra_patterns = build_saas_urls()

# the admin header (the default was "Django administration"). Set here, after
# every app's admin.py ran, because each app also sets site_title/index_title
from django.utils.translation import gettext_lazy as _

admin.site.site_url = "https://mytech.co.mz"
admin.site.site_header = _("Mytech")
admin.site.site_title = _("Mytech")
admin.site.index_title = _("Mytech")



urlpatterns = [
    path('', home, name='home'),
    path('api/', include(router.urls)),
    path('api/', include('django_resaas.urls')),

]

urlpatterns += extra_patterns

# DEBUG only (dev, approved): Django Admin and the DRF browsable API login
# (session). Not registered in production.
if settings.DEBUG:
    urlpatterns += [
        path('admin/', admin.site.urls),
        path('api-auth/', include('rest_framework.urls')),
    ]
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

