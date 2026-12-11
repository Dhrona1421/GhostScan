FROM python:3.12-slim

WORKDIR /app

# System deps for psycopg2, WeasyPrint (PDF rendering), and cryptography.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libcairo2 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /app/uploads /app/reports \
    && groupadd --system ghostscan \
    && useradd --system --create-home --gid ghostscan --home-dir /home/ghostscan ghostscan \
    && chown -R ghostscan:ghostscan /app /home/ghostscan

USER ghostscan
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
