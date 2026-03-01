from django.urls import path
from . import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    # Pages
    path('', views.home, name='home'),
    path('speech-translation/', views.speech_translation,
         name='speech_translation'),
    path('api/translate/', views.translate_speech, name='translate_speech'),
    path('text-to-sign/', views.text_to_sign, name='text_to_sign'),
    path('sign-to-text/', views.sign_to_text, name='sign_to_text'),
    path('document-translation/', views.document_translation,
         name='document_translation'),
    path('image-translation/', views.image_translation, name='image_translation'),
    path('video-dubbing/', views.video_dubbing, name='video_dubbing'),

    # API Endpoints
    path('api/stop-recording/', views.stop_recording, name='stop_recording'),
    path('api/translate-sign-text/', views.translate_sign_text,
         name='translate_sign_text'),
    path('api/upload-audio-file/', views.upload_audio_file,
         name='upload_audio_file'),
    path('api/process-audio/', views.process_audio, name='process_audio'),
    path('api/text-to-sign/', views.api_text_to_sign, name='api_text_to_sign'),
    path('api/process-sign/', views.api_text_to_sign,
         name='process_sign'),  # points to existing view
    path('api/upload-document/', views.upload_document, name='upload_document'),
    path('api/upload-image/', views.upload_image, name='upload_image'),
    path('api/upload-video/', views.upload_video, name='upload_video'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL,
                          document_root=settings.MEDIA_ROOT)
