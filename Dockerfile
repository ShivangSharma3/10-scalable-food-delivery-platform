FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core/ ./core/
COPY delivery/ ./delivery/
COPY frontend/ ./frontend/
RUN useradd --create-home feast && mkdir /data && chown feast /data
USER feast
ENV FOOD_DB=/data/food.db
CMD ["python","-m","uvicorn","core.main:app","--host","0.0.0.0","--port","8009","--no-access-log"]
