#!/bin/bash

# colima nerdctl -- run -d --name my-python-kernel \
#   -v "$(pwd)":/workspace \
#   -w /workspace \
#   ipykernel

colima nerdctl -- run -d --name my-python-kernel \
  ipykernel
