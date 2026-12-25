"""Write the API's OpenAPI document to stdout. Used to generate the dashboard's types."""

import json
import sys

from searchtrace_api.app import create_app
from searchtrace_api.settings import Settings

json.dump(create_app(Settings(database_url="sqlite://")).openapi(), sys.stdout, indent=1)
