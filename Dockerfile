# Backend image: API (gunicorn) and workers share it.
FROM python:3.12-slim

ARG SF_URL=https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-linux-x86-64-universal.tar.gz
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
 && curl -sL "$SF_URL" | tar -xz -C /opt \
 && ln -s "$(find /opt/stockfish -maxdepth 1 -type f -name 'stockfish*' | head -1)" /usr/local/bin/stockfish \
 && apt-get purge -y curl && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY req.txt .
RUN pip install --no-cache-dir -r req.txt
COPY backend backend
COPY openings openings

ENV STOCKFISH_PATH=/usr/local/bin/stockfish PYTHONUNBUFFERED=1
EXPOSE 5000
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:5000", "backend.app:create_app()"]
