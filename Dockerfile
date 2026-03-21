FROM python:3.12-slim

WORKDIR /workspace

COPY . /workspace

CMD ["python3", "app.py", "check-in"]
