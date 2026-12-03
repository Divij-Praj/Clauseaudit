# Stage 1: Build React + Vite PWA bundle
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: FastAPI runtime + compiled deterministic engine + synthetic benchmarks
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY clauseaudit/ ./clauseaudit/
COPY scripts/ ./scripts/
COPY workflows/ ./workflows/
COPY api.py mcp_server.py ./
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN python scripts/generate_contracts.py && python scripts/evaluate.py

EXPOSE 8000
CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}"]
