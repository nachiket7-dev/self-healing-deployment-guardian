FROM --platform=linux/amd64 python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.168.4 uvicorn==0.58.0
COPY app.py .
ARG VERSION
ENV VERSION=$VERSION
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-10000} --no-access-log"]
