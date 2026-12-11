#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

uv sync --locked
uv run --locked python -m unittest discover -v
uv build
