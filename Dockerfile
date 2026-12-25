FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt edge-tts==7.4.2
COPY . .
RUN useradd --system --create-home cms && mkdir /data && chown cms /data
USER cms
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8000
CMD ["sh", "-c", "python manage.py upgrade && exec gunicorn --preload --bind 0.0.0.0:8000 --workers 2 --threads 4 wsgi:app"]
