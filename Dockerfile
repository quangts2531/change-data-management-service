FROM python:3.11-slim-bookworm
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*
COPY requirements.txt constraints.txt ./
RUN python -m pip install --no-cache-dir -c constraints.txt -r requirements.txt
COPY cdms cdms
COPY clients clients
COPY migrations migrations
COPY scripts scripts
CMD ["python","-m","uvicorn","cdms.api:cdms","--host","0.0.0.0","--port","8000"]
