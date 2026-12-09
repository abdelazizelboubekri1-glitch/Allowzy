FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py make_icons.py ./
COPY assets ./assets
RUN python make_icons.py && python -m py_compile app.py
ENV PYTHONUNBUFFERED=1 DATA_DIR=/var/data COOKIE_SECURE=1
EXPOSE 8080
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-8080} --workers 1 --threads 4 --timeout 60 app:app"]
