FROM python:3.12-slim

# libGL/libglib are OpenCascade runtime deps; cadquery wheels need them.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglu1-mesa libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ponytail: warm the OCP import at build time so the first request isn't a 60s cold start
RUN python -c "import cadquery"

COPY app.py index.html ./
RUN useradd -m chisel && chown -R chisel /app
USER chisel

ENV PORT=8000
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT}"]
