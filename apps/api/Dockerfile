FROM python:3.13-slim

WORKDIR /app
COPY pyproject.toml .
COPY loopforge ./loopforge
RUN pip install --no-cache-dir .
COPY . .

EXPOSE 8000
