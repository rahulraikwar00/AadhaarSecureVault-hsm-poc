FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY shared ./shared
COPY business_api ./business_api

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "business_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
