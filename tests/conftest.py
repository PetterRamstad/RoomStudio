"""Keep repository tests independent from developer-local dotenv credentials.

The application loads .env.local during import. Setting these values before test
modules import backend.app prevents a local bearer token or custom CORS origins
from changing the expected behavior of the API tests. Authentication itself is
still covered by the dedicated bearer-token test.
"""
import os

os.environ["ROOMSTUDIO_API_TOKEN"] = ""
os.environ["ROOMSTUDIO_DEPLOYMENT_MODE"] = "local"
os.environ["CORS_ORIGINS"] = "http://localhost:5173,http://127.0.0.1:5173"
