FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common common
COPY services services
COPY database/migrate.py .
COPY gateway/api-gateway/app gateway/app
COPY workers/background-worker/app worker/app
COPY railway/start.py .
ENV PYTHONPATH=/srv PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 GYMSLOT_BUNDLE=1
USER 10001
CMD ["python","start.py"]
