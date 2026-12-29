FROM python:3.11-slim

WORKDIR /app

# System dependencies for OCR and PDF processing
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY engine/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY engine/ .

EXPOSE 8765

CMD ["uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8765"]
