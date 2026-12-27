FROM python:3.12-slim

WORKDIR /app

COPY . /app

ENV HOST=0.0.0.0
ENV PORT=8080
ENV APP_ENV=production
ENV PYTHONUNBUFFERED=1

EXPOSE 8080

CMD ["python3", "-u", "Backend/server.py"]
