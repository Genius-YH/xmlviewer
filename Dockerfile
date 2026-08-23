FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2 libxslt1.1 && rm -rf /var/lib/apt/lists/*

# wheels 디렉터리가 있으면 오프라인 설치, 없으면 온라인 설치(둘 다 지원)
COPY backend/requirements.txt backend/requirements.txt
COPY wheels wheels
RUN if [ -d wheels ] && [ "$(ls -A wheels 2>/dev/null)" ]; then \
      pip install --no-index --find-links=wheels -r backend/requirements.txt; \
    else \
      pip install -r backend/requirements.txt; \
    fi

COPY . .

RUN mkdir -p backend/data/xml

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--app-dir", "backend"]
