FROM python:3.12-slim

WORKDIR /app

# Install dependensi sistem untuk USB HID relay.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libhidapi-hidraw0 \
    libhidapi-libusb0 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
COPY src/ src/

RUN pip install --no-cache-dir .

ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "lane_r700.main"]
