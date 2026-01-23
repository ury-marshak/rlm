# --- STAGE 1: The Builder ---
FROM python:3.12-slim AS builder

# Install build tools needed for any C-extensions (if necessary)
RUN apt-get update && apt-get install -y build-essential

# Install the kernel into a specific folder
RUN pip install --user --no-cache-dir ipykernel

# --- STAGE 2: The Final Product ---
FROM python:3.12-slim

WORKDIR /app

# Only copy the installed packages from the builder stage
# This leaves behind the compilers and the pip cache
COPY --from=builder /root/.local /root/.local

# Copy the kernel client script
COPY run_code.py /app/run_code.py

# Ensure the local bin is in the PATH
ENV PATH=/root/.local/bin:$PATH

# Create the workspace directory
RUN mkdir -p /workspace

CMD ["python3", "-m", "ipykernel_launcher", "--ip=0.0.0.0", "--f=/tmp/conn.json"]
