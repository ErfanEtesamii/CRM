FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# WeasyPrint (RTL PDFs) needs pango; poppler-utils is used by the PDF tests
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 poppler-utils \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-dev.txt ./
RUN --mount=type=cache,target=/root/.cache/pip pip install --default-timeout=30 --retries=20 -r requirements-dev.txt
# the embedded Order Sync engine keeps its own dependency set (backend/ordersync/requirements.txt)
COPY ordersync/requirements.txt /tmp/ordersync-requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip python -m venv /opt/ordersync \
    && /opt/ordersync/bin/pip install --default-timeout=30 --retries=20 -r /tmp/ordersync-requirements.txt
ENV ORDERSYNC_PYTHON=/opt/ordersync/bin/python
COPY . .
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
