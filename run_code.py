#!/usr/bin/env python3
"""Execute code on a running Jupyter kernel and print the result."""
import sys
from jupyter_client import BlockingKernelClient

def run_code(code: str, connection_file: str = "/tmp/conn.json"):
    client = BlockingKernelClient(connection_file=connection_file)
    client.load_connection_file()
    client.start_channels()

    try:
        client.wait_for_ready(timeout=5)
        msg_id = client.execute(code)

        while True:
            msg = client.get_iopub_msg(timeout=10)
            msg_type = msg["msg_type"]
            content = msg["content"]

            if msg_type == "stream":
                print(content["text"], end="")
            elif msg_type == "execute_result":
                print(content["data"].get("text/plain", ""))
            elif msg_type == "error":
                print("\n".join(content["traceback"]), file=sys.stderr)
            elif msg_type == "status" and content["execution_state"] == "idle":
                break
    finally:
        client.stop_channels()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: run_code.py <code>", file=sys.stderr)
        sys.exit(1)
    run_code(" ".join(sys.argv[1:]))
