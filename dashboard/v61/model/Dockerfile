FROM python:3.14-slim AS wheels
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev libjpeg62-turbo-dev zlib1g-dev
COPY requirements.txt /build/requirements.txt
RUN python -m pip wheel --no-cache-dir --wheel-dir /wheels -r /build/requirements.txt

FROM python:3.14-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends libjpeg62-turbo zlib1g && rm -rf /var/lib/apt/lists/*
COPY --from=wheels /wheels /wheels
RUN python -m pip install --only-binary :all: --no-cache-dir --no-index /wheels/*.whl && python -m pip check && rm -rf /wheels

COPY detect.py /detect.py
USER 65534:65534
ENTRYPOINT ["python","-B","-u","/detect.py"]

FROM runtime
USER root
RUN python -c "import urllib.request,hashlib; urllib.request.urlretrieve('https://github.com/TheSpaghettiDetective/obico-server/releases/download/ml-models-2026-11-23/model-weights-5a6b1be1fa.onnx','/failure.onnx'); assert hashlib.file_digest(open('/failure.onnx','rb'),'sha256').hexdigest()=='0a6ebd8e30dbf6a450c50f9c0a5406f04ba7eb1c99fd5996e888c78bb383b9aa'"
USER 65534:65534
