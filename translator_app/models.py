from django.db import models
from django.utils import timezone


class TranslationRecord(models.Model):
    """Model to store translation records"""
    original_text = models.TextField()
    translated_text = models.TextField()
    source_language = models.CharField(max_length=100000)
    target_language = models.CharField(max_length=100000)
    translation_type = models.CharField(max_length=20000)  # speech, text, document, video
    created_at = models.DateTimeField(default=timezone.now)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.translation_type}: {self.original_text[:50]}..."


class SignLanguageGesture(models.Model):
    """Model to store sign language gestures"""
    word = models.CharField(max_length=100)
    gesture = models.TextField()
    description = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)
    
    class Meta:
        ordering = ['word']
    
    def __str__(self):
        return f"{self.word}: {self.gesture}"


class UploadedFile(models.Model):
    """Model to store uploaded files"""
    file = models.FileField(upload_to='uploads/')
    file_type = models.CharField(max_length=20)  # image, video, document
    original_filename = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(default=timezone.now)
    
    class Meta:
        ordering = ['-uploaded_at']
    
    def __str__(self):
        return self.original_filename


class SignPrediction(models.Model):
    label = models.CharField(max_length=128)
    confidence = models.FloatField()
    created_at = models.DateTimeField(auto_now_add=True)
    landmarks_json = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"{self.label} ({self.confidence:.2f})"
