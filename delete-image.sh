#!/usr/bin/env bash
set -e
colima nerdctl -- rm -f my-python-kernel 2>/dev/null || true
colima nerdctl -- rmi ipykernel
