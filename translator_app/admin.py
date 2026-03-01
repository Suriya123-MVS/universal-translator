from django.contrib import admin
from .models import TranslationRecord, SignLanguageGesture, UploadedFile

@admin.register(TranslationRecord)
class TranslationRecordAdmin(admin.ModelAdmin):
    list_display = ['translation_type', 'original_text_short', 'translated_text_short', 'source_language', 'target_language', 'created_at']
    list_filter = ['translation_type', 'source_language', 'target_language', 'created_at']
    search_fields = ['original_text', 'translated_text']
    readonly_fields = ['created_at']
    
    def original_text_short(self, obj):
        return obj.original_text[:50] + "..." if len(obj.original_text) > 50 else obj.original_text
    original_text_short.short_description = 'Original Text'
    
    def translated_text_short(self, obj):
        return obj.translated_text[:50] + "..." if len(obj.translated_text) > 50 else obj.translated_text
    translated_text_short.short_description = 'Translated Text'

@admin.register(SignLanguageGesture)
class SignLanguageGestureAdmin(admin.ModelAdmin):
    list_display = ['word', 'gesture', 'description', 'created_at']
    list_filter = ['created_at']
    search_fields = ['word', 'gesture', 'description']
    readonly_fields = ['created_at']

@admin.register(UploadedFile)
class UploadedFileAdmin(admin.ModelAdmin):
    list_display = ['original_filename', 'file_type', 'uploaded_at']
    list_filter = ['file_type', 'uploaded_at']
    search_fields = ['original_filename']
    readonly_fields = ['uploaded_at']
