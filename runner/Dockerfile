FROM mcr.microsoft.com/playwright/python:v1.66.1-noble
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --break-system-packages --ignore-installed -r requirements.txt
COPY server.py jobs.py ./
COPY vendor vendor
USER pwuser
CMD ["python3", "server.py"]
