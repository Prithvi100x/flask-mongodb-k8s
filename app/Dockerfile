FROM python:3.11-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m appuser
USER 10001
COPY app.py storage.py ./

FROM base AS test
COPY test_api.py .
RUN python -m unittest -v test_api && touch /tmp/tested

FROM base
COPY --from=test /tmp/tested /tmp/tested
EXPOSE 5000
CMD ["gunicorn", "-w", "2", "--threads", "4", "-b", "0.0.0.0:5000", "app:app"]
