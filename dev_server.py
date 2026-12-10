"""Run the plugin on its own, for development and for proving the UI.

    HERMES_FILES_ROOTS=~/demo-files python3 dev_server.py

Serves the same router the dashboard mounts, so what you see here is what the
customer gets — minus the dashboard's chrome.
"""

import os

import uvicorn
from fastapi import FastAPI

from dashboard import plugin_api

app = FastAPI(title="hermes-files")
app.include_router(plugin_api.router, prefix="/api/plugins/hermes-files")

if __name__ == "__main__":
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8140")), log_level="warning")
