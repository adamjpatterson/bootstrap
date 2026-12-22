FROM python:3.13-slim-bookworm AS build
WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
RUN python -m pip wheel --no-cache-dir --wheel-dir /wheels .

FROM python:3.13-slim-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates curl git passwd util-linux \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --user-group --create-home \
       --home-dir /home/bootstrap-worker --shell /usr/sbin/nologin bootstrap-worker \
    && python -m venv /opt/bootstrap-graph/venv \
    && install -d -o root -g root -m 755 /srv/bootstrap-graph/instances
COPY --from=build /wheels /wheels
RUN /opt/bootstrap-graph/venv/bin/python -m pip install --no-cache-dir --no-index \
      --find-links /wheels bootstrap-graph \
    && rm -rf /wheels
ENV PATH="/opt/bootstrap-graph/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /opt/bootstrap-graph
EXPOSE 8080
STOPSIGNAL SIGINT
ENTRYPOINT ["/opt/bootstrap-graph/venv/bin/python", "-I", "-m", "bootstrap_graph"]
CMD ["--serve", "--bind", "0.0.0.0", "--port", "8080", "--browse-root", "/srv/bootstrap-graph/instances", "--worker-user", "bootstrap-worker", "--json"]
