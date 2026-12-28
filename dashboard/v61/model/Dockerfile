FROM python:3.11-slim
COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir --only-binary=:all: -r /requirements.txt
COPY detect.py /detect.py
RUN python -c "import urllib.request,hashlib; urllib.request.urlretrieve('https://github.com/TheSpaghettiDetective/obico-server/releases/download/ml-models-2026-11-23/model-weights-5a6b1be1fa.onnx','/failure.onnx'); assert hashlib.file_digest(open('/failure.onnx','rb'),'sha256').hexdigest()=='0a6ebd8e30dbf6a450c50f9c0a5406f04ba7eb1c99fd5996e888c78bb383b9aa'"
USER 65534:65534
ENTRYPOINT ["python","-B","-u","/detect.py"]
