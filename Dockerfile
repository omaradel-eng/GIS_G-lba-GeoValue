FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=10000
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /project
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY *.npz *.csv *.gpkg ./data/
COPY prepare.py .
RUN python prepare.py
COPY app.py core.py ./
COPY web/ web/
USER 1000:1000
CMD ["sh", "-c", "exec python -m uvicorn app:app --host 0.0.0.0 --port $PORT --workers 1 --limit-concurrency 24 --no-access-log"]
