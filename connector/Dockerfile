FROM python:3.15-slim AS wheels
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev libjpeg62-turbo-dev zlib1g-dev
COPY connector/requirements.txt /build/requirements.txt
RUN python -m pip wheel --no-cache-dir --wheel-dir /wheels -r /build/requirements.txt

FROM python:3.15-slim
RUN apt-get update && apt-get install -y --no-install-recommends libjpeg62-turbo zlib1g && rm -rf /var/lib/apt/lists/*
COPY --from=wheels /wheels /wheels
RUN python -m pip install --only-binary :all: --no-cache-dir --no-index /wheels/*.whl && python -m pip check && rm -rf /wheels

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    QIDI_STAGING_DIR=/staging

RUN mkdir -p /staging \
    && chmod 0555 /staging

COPY reference_scope.py connector/calibrate.py connector/managed.py tracking67.py guard89.py connector/server.py connector/printer_queries.py dashboard/v62/bridge.py /app/

RUN python -m py_compile /app/server.py

USER 65534:65534

EXPOSE 8000

CMD ["python", "/app/server.py"]
