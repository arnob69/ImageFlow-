from django.db import models
import uuid

class Project(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    title = models.CharField(max_length=255, default="Untitled Reel")
    template_id = models.CharField(max_length=64, default="ring-stream")
    frame = models.CharField(max_length=16, default="1:1")
    loop = models.FloatField(default=16.0)
    thumb = models.TextField(blank=True, default="")
    project_data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.title} ({self.id})"


class MediaAsset(models.Model):
    id = models.CharField(max_length=64, primary_key=True)
    name = models.CharField(max_length=255, default="")
    kind = models.CharField(max_length=32, default="image")  # image, video, audio, logo
    file = models.FileField(upload_to="uploads/", blank=True, null=True)
    width = models.IntegerField(default=0)
    height = models.IntegerField(default=0)
    aspect = models.FloatField(default=1.0)
    thumb = models.TextField(blank=True, default="")
    swatches = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} [{self.kind}] ({self.id})"


class ExportJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project_id = models.CharField(max_length=64)
    format = models.CharField(max_length=32, default="mp4")
    preset = models.CharField(max_length=64, default="default")
    file_path = models.CharField(max_length=512, blank=True, default="")
    file_url = models.CharField(max_length=512, blank=True, default="")
    status = models.CharField(max_length=32, default="completed")
    file_size_mb = models.FloatField(default=0.0)
    duration_seconds = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Export {self.id} ({self.format}) - {self.status}"


class TemplateConfig(models.Model):
    id = models.CharField(max_length=128, primary_key=True)
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=64, default="3d")
    slots = models.IntegerField(default=12)
    loop = models.FloatField(default=16.0)
    card_ratio = models.CharField(max_length=32, default="1:1")
    is_pro = models.BooleanField(default=False)
    is_new = models.BooleanField(default=False)
    thumb_url = models.CharField(max_length=255, blank=True, default="")
    description = models.TextField(blank=True, default="")
    options = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['category', 'name']

    def __str__(self):
        return f"{self.name} [{self.category}] ({self.id})"


class PlaceholderImage(models.Model):
    slot_number = models.IntegerField(unique=True)
    title = models.CharField(max_length=255, blank=True, default="")
    image_file = models.FileField(upload_to="placeholders/", blank=True, null=True)
    custom_url = models.CharField(max_length=512, blank=True, default="")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['slot_number']

    def __str__(self):
        return f"Slot #{self.slot_number} - {self.title or 'Default'}"
