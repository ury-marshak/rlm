colima nerdctl -- run -d --name my-python-kernel \
  -v "$(pwd)":/workspace \
  -w /workspace \
  ipykernel
