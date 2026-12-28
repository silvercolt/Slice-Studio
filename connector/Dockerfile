FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    QIDI_STAGING_DIR=/staging

COPY connector/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && mkdir -p /staging \
    && chmod 0555 /staging

COPY tracking67.py guard89.py connector/server.py /app/

RUN python -m py_compile /app/server.py

USER 65534:65534

EXPOSE 8000

CMD ["python", "/app/server.py"]
