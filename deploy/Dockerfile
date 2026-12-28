FROM docker:28-cli AS cli
FROM python:3.12-slim
COPY --from=cli /usr/local/bin/docker /usr/local/bin/docker
RUN ln -s /usr/local/bin/python3 /usr/bin/python3
COPY deploy/requirements.lock /tmp/requirements.lock
RUN python -m pip install --require-hashes --no-cache-dir --only-binary :all: -r /tmp/requirements.lock && python -m pip check
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
USER 65534:65534
