FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /service
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 cafe
COPY . .
USER cafe
EXPOSE 8000
ENTRYPOINT ["sh", "/service/entrypoint.sh"]
