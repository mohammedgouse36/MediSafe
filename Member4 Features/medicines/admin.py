from django.contrib import admin

# Register your models here.

from .models import NotificationLog, DisposalRecord

admin.site.register(NotificationLog)
admin.site.register(DisposalRecord)
