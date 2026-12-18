#!/bin/sh
# Local Mac launcher. Keep this private terminal open for the setup code.
set -eu
cd "$(dirname "$0")"
echo "Walking Cities Parking"
echo "The first launch downloads the app’s components. Leave this window open."
/bin/sh ./start
address=$(docker compose port parking 8000)
case "$address" in
    127.0.0.1:*) port=${address#127.0.0.1:} ;;
    *) echo "Check your installation’s address before opening it."; exit 1 ;;
esac
case "$port" in *[!0-9]*|"") exit 1 ;; esac
open "http://localhost:$port/"
echo "The app keeps running in Docker when you close this window."
