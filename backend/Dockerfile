FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# navegador para as fontes que montam a lista com JavaScript (FAPERGS, FAPEMIG)
RUN playwright install --with-deps chromium
COPY . .
ENV RADAR_SCHEDULER=1 RADAR_DB=/data/radar.db
VOLUME /data
EXPOSE 8000
CMD ["python", "-m", "radar", "serve"]
