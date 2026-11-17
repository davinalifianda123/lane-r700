FROM python:3.12-slim

WORKDIR /app

# Install dependensi sistem (untuk psutil dan hidapi)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libhidapi-hidraw0 \
    libhidapi-libusb0 \
    udev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install --no-cache-dir -e .

COPY src/ src/

# Buat direktori untuk data persisten
RUN mkdir -p var

ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "lane_r700.main"]
