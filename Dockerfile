FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY scrapeflow ./scrapeflow
RUN pip install --no-cache-dir . && useradd --create-home --uid 1000 scrapeflow

USER scrapeflow
WORKDIR /data
VOLUME ["/data"]
EXPOSE 8750
ENTRYPOINT ["scrapeflow"]
# Put scrapeflow.yml in the mounted folder; data and reports are written next to it.
CMD ["schedule", "/data/scrapeflow.yml"]
