# One image for each version: the base, with the files that the release changes copied over it. A version can also leave one
# of those out (WITHOUT), so that a broken release can be tried without the change that broke it. Which versions there
# are is worked out in backend/app/online/catalog.py.
FROM --platform=linux/amd64 python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.168.4 uvicorn==0.58.0
ARG RELEASE
ARG VERSION=$RELEASE
ARG WITHOUT=about.txt
COPY base/ ./
COPY releases/$RELEASE/ ./
COPY base/$WITHOUT ./
ENV VERSION=$VERSION
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-10000} --no-access-log"]
