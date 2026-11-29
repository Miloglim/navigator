# Supply curl from a pinned internal Bookworm image without an APT step on Jenkins.
FROM harbor.sa.iyunquna.com/yqn-library/fc_sandbox_v2:20260903@sha256:1864a44b2df21e11559985921dbf3a18c2a8321eaa4cfc0e788e098824b981ae AS curl-tools
COPY deploy/export_curl_runtime.py /tmp/export_curl_runtime.py
RUN python3 /tmp/export_curl_runtime.py /tmp/curl-runtime

FROM harbor.sa.iyunquna.com/yqn-library/python:3.12.3-slim-uv

ENV LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_PROGRESS_BAR=off \
    PIP_NO_CACHE_DIR=1

ARG APP_PORT=8795
ARG PACKAGE_PATH
ARG ENV
ARG IMAGE_TAG
ARG GIT_COMMIT

ENV APP_PORT=${APP_PORT} \
    PACKAGE_PATH=${PACKAGE_PATH} \
    ENV=${ENV} \
    IMAGE_TAG=${IMAGE_TAG} \
    CODE_VERSION=${GIT_COMMIT} \
    APP_ID=22125 \
    APP_NAME=yqn_navigator \
    YQN_APOLLO_ENV=${ENV} \
    APOLLO_NAMESPACE=application \
    APOLLO_REQUIRED=1 \
    NAVIGATOR_DOWNLOADS_DIR=/var/lib/navigator/downloads

USER root

COPY --from=curl-tools /tmp/curl-runtime/ /

RUN curl --version \
    && mkdir -p /opt/web/ws-${APP_PORT}/logs /var/lib/navigator/downloads \
    && chmod -R 755 /opt/web \
    && chmod 1777 /tmp

WORKDIR /opt/web/ws-${APP_PORT}

COPY 运价项目/Database/requirements-postgres.txt ./requirements-postgres.txt
RUN pip install --no-cache-dir --progress-bar off \
    -r requirements-postgres.txt \
    -i https://mirrors.aliyun.com/pypi/simple/ \
    --trusted-host mirrors.aliyun.com

COPY 运价项目 ./运价项目
COPY AGENTS.md ./AGENTS.md

RUN groupadd --system navigator \
    && useradd --system --gid navigator --home-dir /opt/web/ws-${APP_PORT} --shell /usr/sbin/nologin navigator \
    && mkdir -p ./运价项目/Database/.runtime ./运价项目/Database/images ./运价项目/Database/backup ./运价项目/Skill/heartbeat-data /opt/web/ws-${APP_PORT}/logs \
    && touch ./运价项目/Database/ops/postgres-backup-status.json \
    && touch ./运价项目/Database/token_manual.txt \
    && chown -R navigator:navigator ./运价项目/Database/.runtime ./运价项目/Database/images ./运价项目/Database/backup ./运价项目/Database/ops/postgres-backup-status.json ./运价项目/Database/token_manual.txt ./运价项目/Skill/heartbeat-data /opt/web/ws-${APP_PORT}/logs /var/lib/navigator \
    && chmod 700 ./运价项目/Database/.runtime

ENV PYTHONPATH="/opt/web/ws-${APP_PORT}/运价项目"

USER navigator
WORKDIR /opt/web/ws-${APP_PORT}/运价项目/Database

EXPOSE ${APP_PORT} 8797

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os, urllib.request; port=os.environ.get('APP_PORT','8795'); raise SystemExit(0 if urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health/live', timeout=3).status == 200 else 1)"

CMD ["sh", "-c", "exec python manual_server.py --host 0.0.0.0 --port \"${APP_PORT:-8795}\" --backend postgres"]
