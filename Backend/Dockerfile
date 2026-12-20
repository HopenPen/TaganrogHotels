FROM python:3.12-alpine3.22
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apk add --no-cache postgresql17-client tzdata ca-certificates \
    && addgroup -g 10001 app && adduser -D -u 10001 -G app app
WORKDIR /app
COPY Backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY Backend/app ./app
COPY Backend/migrations ./migrations
COPY Backend/alembic.ini ./alembic.ini
RUN mkdir -p /app/storage && chown app:app /app/storage
USER app
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
