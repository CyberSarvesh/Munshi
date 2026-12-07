# Munshi demo: one container, one port. Secrets come from environment variables, never from the image.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY munshi ./munshi
COPY samples ./samples
COPY data ./data

RUN useradd --create-home --shell /usr/sbin/nologin munshi
USER munshi

EXPOSE 8000
CMD ["python", "-m", "munshi.demo"]
