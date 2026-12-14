#!/bin/sh
set -eu
cd "$(dirname "$0")"
for bin in "${PYTHON:-python3}" /opt/homebrew/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/local/bin/python3; do
    if "$bin" -I -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
        exec "$bin" -I -X utf8 src/start.py "$@"
    fi
done
echo 'Python 3.11 以降をインストールしてください。'
exit 1
