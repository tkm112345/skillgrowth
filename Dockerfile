FROM node:26-slim@sha256:e6bedef217677b276c591795e169840edd9096dbf13f29df8ef8d1856b8820bc AS frontend-build
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci --ignore-scripts
COPY frontend .
RUN npm run build

FROM python:3.14-slim@sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170
WORKDIR /app

# gosu drops root privileges after the entrypoint chowns the /app/data
# mount, so existing installs whose data dir was created by the old,
# always-root image still work after upgrading.
RUN apt-get update && apt-get install -y --no-install-recommends gosu \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin app

COPY requirements.txt .
# The base image's bundled pip can lag behind its vendored certifi/urllib3
# security fixes; the floor keeps it at least at a known-patched release.
RUN pip install --no-cache-dir --upgrade "pip>=26.2.2" \
    && pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY extensions ./extensions
COPY VERSION .
COPY --from=frontend-build /frontend/dist ./frontend/dist
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

VOLUME ["/app/data"]
EXPOSE 8000

# Defined here rather than in docker-compose.yml so it also applies to
# `docker run` and other orchestrators — Compose inherits an image's
# HEALTHCHECK automatically, so it doesn't need its own duplicate section.
# Uses stdlib urllib instead of curl to avoid an extra apt package.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=3)" || exit 1

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
