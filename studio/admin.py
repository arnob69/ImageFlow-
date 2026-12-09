from django.contrib import admin

from .models import MediaAsset, PlaceholderImage, TemplateConfig

admin.site.register(MediaAsset)
admin.site.register(PlaceholderImage)
admin.site.register(TemplateConfig)
