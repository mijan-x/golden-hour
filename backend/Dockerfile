# The engine: an always-on Vercel daemon. The event API and the portal are a Vercel function.
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "app.run_engine"]
