FROM python:3.12-alpine
WORKDIR /app
COPY app.py /app/app.py
# BUG: runs as root, missing HEALTHCHECK, shell form CMD
CMD python3 /app/app.py
