import os
DB_PATH = os.getenv("RADAR_DB", "radar.db")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
USER_AGENT = os.getenv("RADAR_USER_AGENT", "InovaBuscaBot/1.0")
SOURCES_FILE = os.getenv("RADAR_SOURCES", os.path.join(os.path.dirname(__file__), "..", "config", "sources.yaml"))
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
SITE_URL = os.getenv("SITE_URL", "")
