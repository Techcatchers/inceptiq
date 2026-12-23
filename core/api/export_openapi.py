"""Write the API's OpenAPI schema to stdout. `make gen-api` turns it into the web's types (PRD 12)."""

import json
import sys

from core.api.main import app

if __name__ == "__main__":
    sys.stdout.write(json.dumps(app.openapi(), indent=2) + "\n")
