FROM python:3.13.16-slim@sha256:5434c2206183169a6c2b11d6156b775a02cce9a2fd00f9482bb8b9bb785e9b3f

WORKDIR /app

RUN pip install uv
COPY pyproject.toml uv.lock /app/
RUN uv sync --no-dev
COPY docker/entrypoint /usr/local/bin/entrypoint
RUN chmod +x /usr/local/bin/entrypoint
COPY . /app

CMD ["entrypoint", "server"]
