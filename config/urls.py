from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from core.auth_views import SigmaLoginView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),

    # Login con rate limiting (sobreescribe el default de auth.urls)
    path('accounts/login/', SigmaLoginView.as_view(), name='login'),
    path('accounts/', include('django.contrib.auth.urls')),

    # API REST + Swagger (acceso solo para staff)
    path('api/schema/', SpectacularAPIView.as_view(), name='api_schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='api_schema'), name='api_docs'),
    path('api/', include('core.api_urls')),

    path('', include('core.urls')),
]

# Servir archivos media en desarrollo
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    