FROM python:3.11-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
USER 10001:10001

FROM base AS test
COPY app.py storage.py test_api.py ./
RUN python -m unittest -v test_api

FROM base
COPY --from=test /app/app.py /app/storage.py ./
EXPOSE 5000
CMD ["gunicorn", "-w", "2", "--threads", "4", "-b", "0.0.0.0:5000", "app:app"]
