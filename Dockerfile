# Docker Hardened Images (DHI) - requires: docker login dhi.io
# See: https://docs.docker.com/dhi/
ARG REQFILE=requirements.txt
# The -dev variant, for both stages: the running containers keep a shell and
# the usual tools for debugging (docker exec -it <container> bash). The app
# runs as a non-root user that cannot use apt or change the code.
ARG PYTHON_IMAGE=dhi.io/python:3.15-debian13-dev

# ---- build stage ----
FROM ${PYTHON_IMAGE} AS builder

ARG REQFILE
ENV WORK_DIR=/var/local/art17 \
    STATIC_ROOT=/var/local/static \
    DATA_DIR=/var/local/art17-data

# python-ldap has no wheels: it is compiled against the OpenLDAP/SASL headers.
# Over HTTPS: some networks (the Jenkins agents) refuse plain HTTP to dhi.io.
RUN sed -i 's#http://#https://#' /etc/apt/sources.list.d/*.sources \
 && apt-get update \
 && apt-get install -y --no-install-recommends gcc libldap-dev libsasl2-dev \
 && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
COPY requirements*.txt /tmp/req/
RUN /opt/venv/bin/pip install --no-cache-dir -r /tmp/req/$REQFILE \
 && /opt/venv/bin/pip uninstall -y -q pip \
 && /opt/venv/bin/python -m compileall -q /opt/venv

# The application, exactly as it is copied into the runtime image.
WORKDIR $WORK_DIR
COPY . $WORK_DIR/
# - maps/ and factsheets/ in the static files are links to the data volumes
#   (the same paths in the app and the nginx container).
# - The JS bundle (Flask-Assets, used when ASSETS_DEBUG is off) is built now:
#   the code is read-only at runtime.
# - The static files are copied to $STATIC_ROOT, the volume served by nginx;
#   the entrypoint refreshes it (COLLECT_STATIC=yes).
RUN chmod 0755 docker-entrypoint.sh docker/healthcheck.py \
 && rm -rf art17/static/maps art17/static/factsheets art17/static/gen art17/static/.webassets-cache \
 && ln -s $DATA_DIR/maps art17/static/maps \
 && ln -s $DATA_DIR/factsheets art17/static/factsheets \
 && SECRET_KEY=build-only FLASK_APP=manage /opt/venv/bin/flask assets build \
 && rm -rf art17/static/.webassets-cache \
 && /opt/venv/bin/python -m compileall -q $WORK_DIR \
 && mkdir -p $STATIC_ROOT $DATA_DIR/maps $DATA_DIR/factsheets \
 && cp -a art17/static/. $STATIC_ROOT/

# ---- runtime stage ----
FROM ${PYTHON_IMAGE}
LABEL maintainer="EEA: IDM2 C-TEAM <eea-edw-c-team-alerts@googlegroups.com>"

ARG APP_UID=10001
ARG APP_GID=10001

ENV WORK_DIR=/var/local/art17 \
    STATIC_ROOT=/var/local/static \
    DATA_DIR=/var/local/art17-data \
    FLASK_APP=manage \
    PORT=5000 \
    PATH=/opt/venv/bin:/usr/bin:/bin \
    HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# - The OpenLDAP and SASL libraries python-ldap is linked against.
# - Remove the C/kernel/Python headers of the -dev variant (nothing is compiled
#   at runtime, and linux-libc-dev alone carries ~150 kernel CVEs for Trivy).
# - Install the security updates published since the base image was built.
#   Over HTTPS: some networks (the Jenkins agents) refuse plain HTTP to dhi.io.
#   If the package repositories cannot be reached at all, the build fails here
#   (libldap is needed), so the upgrade itself is not optional.
# - DHI also lists its packages in /var/lib/dpkg/status.d (read by scanners
#   such as Trivy), which apt does not update: after the purge/upgrade above it
#   still shows the removed headers and the old versions. Every package in it
#   is also in the real dpkg database, so it is removed and scanners report
#   what is actually installed.
# - The image has no useradd: add the app user and group directly. No login
#   shell, no password.
# - The system pip is not needed at runtime (scanners flag its vendored libraries).
RUN sed -i 's#http://#https://#' /etc/apt/sources.list.d/*.sources \
 && apt-get update \
 && apt-get install -y --no-install-recommends libldap2 libsasl2-2 \
 && apt-get purge -y linux-libc-dev \
 && apt-get autoremove -y --purge \
 && apt-get upgrade -y \
 && rm -rf /var/lib/apt/lists/* \
 && rm -rf /var/lib/dpkg/status.d \
 && echo "app:x:${APP_GID}:" >> /etc/group \
 && echo "app:x:${APP_UID}:${APP_GID}:app:/tmp:/usr/sbin/nologin" >> /etc/passwd \
 && (python -m pip uninstall -y -q --break-system-packages pip || true)

COPY --from=builder /opt/venv /opt/venv
# Code stays root-owned: the app user can read but not modify it.
COPY --from=builder /var/local/art17 /var/local/art17
# The only places the app user may write to: the static files volume (nginx),
# the data volumes (maps, factsheet PDFs) and /tmp (admin uploads).
COPY --from=builder --chown=${APP_UID}:${APP_GID} /var/local/static /var/local/static
COPY --from=builder --chown=${APP_UID}:${APP_GID} /var/local/art17-data /var/local/art17-data

WORKDIR $WORK_DIR
USER ${APP_UID}:${APP_GID}

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD ["python", "docker/healthcheck.py"]

# A Python script; the name is kept for docker-compose and the Helm chart.
ENTRYPOINT ["./docker-entrypoint.sh"]
