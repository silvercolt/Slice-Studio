FROM ubuntu:22.04 AS vendor-libs
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    libwebkit2gtk-4.0-37 libtiff5
# Collect the real older SONAMEs and their dependencies. Never alias newer ABIs.
RUN set -eu; mkdir /candidate; \
    for lib in /usr/lib/x86_64-linux-gnu/libwebkit2gtk-4.0.so.37 /usr/lib/x86_64-linux-gnu/libtiff.so.5; do \
      cp -L "$lib" /candidate/; \
      ldd "$lib" | awk '$2 == "=>" && $3 ~ /^\// {print $3}' | xargs -r cp -Lt /candidate/; \
    done

FROM ubuntu:26.04 AS runtime
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    libgtk-3-0t64 libgl1 libgl1-mesa-dri gstreamer1.0-plugins-base xvfb xauth fonts-dejavu-core \
    libegl1 libdeflate0 libdw1t64 libenchant-2-2 libevdev2 libgstreamer-gl1.0-0 libgudev-1.0-0 \
    libharfbuzz-icu0 libhyphen0 libjbig0 libjpeg-turbo8 libmanette-0.2-0 libpsl5t64 libsecret-1-0 \
    libsoup-2.4-1 libsqlite3-0 libwayland-server0 libwebp7 libwebpdemux2 libwebpmux3 libwoff1 libxslt1.1 \
    && rm -rf /var/lib/apt/lists/*

FROM runtime AS resolve
COPY --from=vendor-libs /candidate/ /candidate/
# Prefer native packages. Copy only SONAMEs missing from the new runtime.
RUN set -eu; mkdir /compat; ldconfig -p | awk '{print $1}' > /native; \
    for lib in /candidate/*; do \
      if ! grep -Fxq "$(basename "$lib")" /native; then cp "$lib" /compat/; fi; \
    done

FROM runtime
COPY --from=resolve /compat/ /opt/qidi-compat/
RUN echo /opt/qidi-compat > /etc/ld.so.conf.d/qidi.conf && ldconfig
COPY --chown=1000:1000 squashfs-root /opt/qidi
ENV HOME=/tmp LIBGL_ALWAYS_SOFTWARE=1
WORKDIR /job
USER 65534:65534
ENTRYPOINT ["xvfb-run","-a","/opt/qidi/AppRun"]
