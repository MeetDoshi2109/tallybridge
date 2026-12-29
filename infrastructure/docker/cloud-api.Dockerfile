FROM python:3.11-slim

WORKDIR /app

COPY apps/cloud-api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY apps/cloud-api/ .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
