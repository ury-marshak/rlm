#!/usr/bin/env bash
set -e
colima nerdctl -- exec my-python-kernel python3 /app/run_code.py "$@"
