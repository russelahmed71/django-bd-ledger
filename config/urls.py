"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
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
from django.urls import path
from bd_ledger.views import (
    dashboard,
    reverse_entry_view,
    invoice_list_create,
    mushak_63_view,
    mfs_webhook_api,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", dashboard, name="dashboard"),
    path("reverse/<uuid:entry_id>/", reverse_entry_view, name="reverse_entry"),
    path("invoices/", invoice_list_create, name="invoices"),
    path("invoices/<uuid:invoice_id>/mushak-6-3/", mushak_63_view, name="mushak_63"),
    path("api/webhooks/mfs/", mfs_webhook_api, name="mfs_webhook_api"),
]
