from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('dreamlens_core.urls')),
    path('oauth/', include('social_django.urls', namespace='social')),
]

handler404 = 'dreamlens_core.views.pages.custom_404'
