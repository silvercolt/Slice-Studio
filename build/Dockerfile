FROM ubuntu:26.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libwebkit2gtk-4.0-37 libgl1 libgl1-mesa-dri libtiff5 gstreamer1.0-plugins-base xvfb xauth fonts-dejavu-core && apt-get clean
COPY --chown=1000:1000 squashfs-root /opt/qidi
ENV HOME=/tmp LIBGL_ALWAYS_SOFTWARE=1
WORKDIR /job
USER 65534:65534
ENTRYPOINT ["xvfb-run","-a","/opt/qidi/AppRun"]
