FROM python:3.12-slim
WORKDIR /code
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY Machine_Learning_Essentials.pdf ./
COPY data ./data
COPY app ./app
# Download the embedding model and build the index now, so that the container starts fast.
ENV FASTEMBED_CACHE_PATH=/code/models
RUN python -m app.chat.search
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
