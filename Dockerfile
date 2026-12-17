FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860 \
    FNF_VOCALREMOVER_OUTPUT_DIR=/data/jobs

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgomp1 \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install a CPU-only PyTorch build first to avoid downloading CUDA libraries
# into a CPU-only container. Demucs declares torch as a dependency.
RUN python -m pip install --upgrade pip \
    && python -m pip install --index-url https://download.pytorch.org/whl/cpu torch

COPY requirements.txt ./requirements.txt
RUN python -m pip install -r requirements.txt

COPY app.py ./app.py
COPY fnf_vocalremover ./fnf_vocalremover

RUN mkdir -p /data/jobs
EXPOSE 7860

CMD ["python", "app.py"]
