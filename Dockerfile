FROM python:3.12-slim-bookworm
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.12.20 /uv /bin/uv
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY wecom_examples/ wecom_examples/
RUN uv sync --locked --no-dev --no-editable && useradd --create-home --uid 10001 runner \
    && mkdir /data && chown runner /data
USER runner
ENTRYPOINT ["/app/.venv/bin/wecom", "--config", "/data/config.toml"]
CMD ["demo"]
