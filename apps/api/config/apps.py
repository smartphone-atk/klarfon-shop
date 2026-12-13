from django.contrib.admin.apps import AdminConfig


class KlarfonAdminConfig(AdminConfig):
    default_site = "config.admin_site.KlarfonAdminSite"
