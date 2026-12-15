#!/bin/sh

set -e
# WebSockets only (ASGI). HTTP API, migrations and static files are the backend service's job.
# The token travels as a subprotocol (not logged); access logs are noise here.
exec uvicorn core.asgi:application --host 0.0.0.0 --port 8001 --workers 2 --no-access-log
