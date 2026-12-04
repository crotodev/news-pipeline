# syntax=docker/dockerfile:1
# Build from the service directory with --build-context contracts=./contracts (root-relative).
FROM python:3.11-slim@sha256:5be45dbade29bebd6886af6b438fd7e0b4eb7b611f39ba62b430263f82de36d2 AS production
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /workspace/services/news-analytics
COPY pyproject.toml requirements.lock ./
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
# Preserve app/domain/contracts.py's repository-relative contract location.
COPY --from=contracts /analytics/v1 /workspace/contracts/analytics/v1
RUN pip install --constraint requirements.lock . \
    && useradd --uid 10001 --create-home analytics \
    && install -d -o 10001 -g 10001 /var/lib/analytics/artifacts
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers", "--no-access-log"]

FROM production AS test
USER root
RUN pip install --constraint requirements.lock ".[test]"
COPY --chown=10001:10001 tests ./tests
RUN chown 10001:10001 /workspace/services/news-analytics
USER 10001
CMD ["python", "-m", "pytest", "tests", "-q"]
