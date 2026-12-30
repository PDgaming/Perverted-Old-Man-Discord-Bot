#!/bin/bash

cd "$(dirname "$0")" || exit 1

exec /home/user/.local/bin/uv run src/main.py "$@"
