"""Production entry point: migrate the database, then serve.

One process does both, so a cold start pays for the imports only once.
"""

import os

import uvicorn
from alembic import command
from alembic.config import Config

if __name__ == "__main__":
    command.upgrade(Config("alembic.ini"), "head")
    # One worker: each one loads the model. Most hosts choose the port.
    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))  # noqa: S104
