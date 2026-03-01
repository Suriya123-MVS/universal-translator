from django.urls import re_path
from translator_app import consumers

websocket_urlpatterns = [
    re_path(r'ws/meeting/(?P<meeting_id>\w+)/$', consumers.MeetingTranslationConsumer.as_asgi()),
    re_path(r'ws/doc/(?P<job_id>[^/]+)/$',       consumers.DocTranslationConsumer.as_asgi()),
    re_path(r'ws/camera/$',                       consumers.CameraTranslationConsumer.as_asgi()),
    re_path(r'ws/workspace/(?P<workspace_id>\w+)/$', consumers.WorkspaceConsumer.as_asgi()),
    re_path(r'ws/clipboard/$',                    consumers.ClipboardConsumer.as_asgi()),
    re_path(r'ws/api/translate/$',                consumers.APIConsumer.as_asgi()),
    re_path(r'ws/sign-detect/$',                  consumers.SignDetectionConsumer.as_asgi()),
    re_path(r'ws/dubbing/(?P<video_id>\w+)/$',      consumers.StreamingDubbingConsumer.as_asgi()),
]
