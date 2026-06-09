"""Migrate the database and start the API server."""

import os
import sys

from migrate import migrate

if __name__ == "__main__":
    migrate()
    args = ["uvicorn", "loopforge.main:app", "--host", "0.0.0.0", "--port", "8000", *sys.argv[1:]]
    os.execvp(args[0], args)
