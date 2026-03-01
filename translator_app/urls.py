from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from . import views

urlpatterns = [
    # ---------- AR Translation ----------
    path('ar-translation/', views.ar_translation, name='ar_translation'),
    path('api/ar-translate/', views.api_ar_translate, name='api_ar_translate'),

    # ---------- Pages ----------
    path('', views.home, name='home'),
    path('speech-translation/', views.speech_translation,
         name='speech_translation'),
    path('text-to-sign/', views.text_to_sign, name='text_to_sign'),
    path('sign-to-text/', views.sign_to_text, name='sign_to_text'),
    path('live-sign-detection/', views.live_sign_detection, name='live_sign_detection'),
    path('document-translation/', views.document_translation,
         name='document_translation'),
    path('image-translation/', views.image_translation, name='image_translation'),
    path('video-dubbing/', views.video_dubbing, name='video_dubbing'),

    # ---------- Speech Translation API ----------
    path('api/translate-speech/', views.translate_speech, name='translate_speech'),
    path('api/translate/', views.translate_speech, name='translate'),  # legacy alias used by frontend
    path('api/stop-recording/', views.stop_recording, name='stop_recording'),

    # ---------- Export API ----------
    path('export/docx/', views.export_text_docx, name='export_text_docx'),

    # ---------- Sign Language API ----------
    path('api/text-to-sign/', views.api_text_to_sign, name='api_text_to_sign'),
    path('api/translate-sign-text/', views.translate_sign_text,
         name='translate_sign_text'),

    # ---------- Document & Image OCR ----------
    path('api/upload-document/', views.upload_document, name='upload_document'),
    path('api/upload-image/', views.upload_image, name='upload_image'),

    # ---------- Audio & Video API ----------
    path('api/upload-audio/', views.upload_audio_file, name='upload_audio_file'),
    path('api/upload-audio-file/', views.upload_audio_file, name='upload_audio_file_legacy'),
    path('api/process-audio/', views.process_audio, name='process_audio'),
    path('api/upload-video/', views.upload_video, name='upload_video'),
    path('real-time-conversation/', views.real_time_conversation, name='real_time_conversation'),
    path('api/translate-conversation/', views.translate_conversation, name='translate_conversation'),
    path('meeting-live-translation/', views.meeting_live_translation, name='meeting_live_translation'),
    path('api/translate-meeting-stream/', views.translate_meeting_stream, name='translate_meeting_stream'),
    # ---------- Translation Records API ----------
    path('api/view-translation/<int:record_id>/', views.view_translation, name='view_translation'),
    
    # ---------- Collaborative Workspace ----------
    path('workspace/', views.workspace_list, name='workspace_list'),
    path('workspace/<str:workspace_id>/', views.workspace_detail, name='workspace_detail'),
    path('clipboard/', views.shared_clipboard, name='shared_clipboard'),
    # ---------- Developer API ----------
    path('developer/api-docs/', views.api_docs, name='api_docs'),
]

# ---------- Media Files ----------
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL,
                          document_root=settings.MEDIA_ROOT)
