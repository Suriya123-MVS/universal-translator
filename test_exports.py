import json
from django.test import RequestFactory
from translator_app.views import export_text_image, export_text_pdf

factory = RequestFactory()

# Test Image Export
text = "مرحبا بالعالم" # Arabic for "Hello World"
req = factory.post('/export/image/', data=json.dumps({"text": text}), content_type='application/json')
res = export_text_image(req)
print("Image Export Status:", res.status_code)
with open("test_out.jpg", "wb") as f:
    f.write(res.content)

# Test PDF Export
req2 = factory.post('/export/pdf/', data=json.dumps({"text": text}), content_type='application/json')
res2 = export_text_pdf(req2)
print("PDF Export Status:", res2.status_code)
with open("test_out.pdf", "wb") as f:
    f.write(res2.content)
