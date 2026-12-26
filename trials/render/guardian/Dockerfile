# Built from the root of the repository, because it uses the guardian's real rules.
FROM --platform=linux/amd64 python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.168.4 uvicorn==0.58.0 httpx==0.29.0
COPY backend/app/__init__.py app/__init__.py
COPY backend/app/domain app/domain
COPY trials/render/guardian/*.py ./
CMD ["sh", "-c", "exec uvicorn service:api --host 0.0.0.0 --port ${PORT:-10000} --no-access-log"]
