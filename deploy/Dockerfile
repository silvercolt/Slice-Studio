FROM docker:28-cli AS cli
FROM python:3.12-slim
COPY --from=cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=cli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
RUN ln -s /usr/local/bin/python3 /usr/bin/python3
COPY deploy/requirements.lock /tmp/requirements.lock
RUN python -m pip install --require-hashes --no-cache-dir --only-binary :all: -r /tmp/requirements.lock && python -m pip check
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /opt/slice-studio
COPY compose.execution.yaml compose.calibration.yaml core_workers.py reference_scope.py hardware.py advisor_bundle.py component_install.py broker_client.py broker_transport.py execution.py broker_jobs.py broker_server.py broker_workers.py component_catalog.py LICENSE VERSION slice slicer_runtime.py box42.py guard89.py initialize.py prepare.py qidi_preview.py studio_config.py tracking67.py ./
COPY dashboard/first_references.py dashboard/inventory.py dashboard/fleet_registry.py dashboard/fleet.py dashboard/identity.py dashboard/components.py dashboard/setup_checks.py dashboard/setup_state.py dashboard/preferences.py dashboard/readiness.py dashboard/health.py dashboard/route_guards.py dashboard/app.py dashboard/control69.py dashboard/dispatch89.py dashboard/eta68.py dashboard/jobs91.py dashboard/printer_copy.py dashboard/learning70.py dashboard/multi88.py dashboard/previews91.py dashboard/sample.py dashboard/v6monitor.py dashboard/
COPY dashboard/lan/studio_lan.py dashboard/lan/
COPY dashboard/static/fleet.js dashboard/static/OrbitControls.js dashboard/static/STLLoader.js dashboard/static/THREE-LICENSE.txt dashboard/static/app.js dashboard/static/center79.css dashboard/static/center79.js dashboard/static/icon.svg dashboard/static/index.html dashboard/static/jobs91.css dashboard/static/jobs91.js dashboard/static/layout.css dashboard/static/monitor-card.js dashboard/static/monitor.css dashboard/static/pathreview66.js dashboard/static/setup.css dashboard/static/calibration.js dashboard/static/components.js dashboard/static/settings.js dashboard/static/setup.js dashboard/static/style.css dashboard/static/three.js dashboard/static/toolmodel66.js dashboard/static/viewer.js dashboard/static/
COPY dashboard/v61/__init__.py dashboard/v61/archive91.py dashboard/v61/feedback.py dashboard/v61/graph86.py dashboard/v61/infer66.py dashboard/v61/mailer.py dashboard/v61/notify.py dashboard/v61/push.py dashboard/v61/stream66.py dashboard/v61/sw.js dashboard/v61/vision.py dashboard/v61/
COPY dashboard/v61/model/detect.py dashboard/v61/model/
COPY dashboard/v62/bridge.py dashboard/v62/local.py dashboard/v62/
COPY dashboard/v63/rich.py dashboard/v63/
COPY dashboard/v65/runs.py dashboard/v65/
COPY dashboard/v66/review66.py dashboard/v66/
COPY target_scope.py ./
COPY dashboard/target_guard.py dashboard/
COPY dashboard/chat_routes.py dashboard/chat_access.py dashboard/
COPY dashboard/static/chat.js dashboard/static/
COPY examples/slots/1.json examples/slots/2.json examples/slots/3.json examples/slots/4.json examples/slots/
RUN python initialize.py && mkdir -m 0700 dashboard/v63/events dashboard/v61/outbox dashboard/v61/devices && chown -R 65534:65534 jobs slots profiles bases library smoke dashboard/v63/events dashboard/v61/outbox dashboard/v61/devices dashboard/monitor dashboard/static/twist.stl dashboard/static/experience85.json dashboard/v61/manual-only dashboard/v61/.initialized
USER 65534:65534
CMD ["python", "dashboard/app.py"]
COPY dashboard/fleet_status.py dashboard/
COPY dashboard/static/core-checks.js dashboard/static/core-guide.js dashboard/static/
COPY dashboard/static/fleet-overview.js dashboard/static/
