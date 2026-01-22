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

def print_help():
    help_text = """Usage: run_code.py [OPTION] [CODE]

Execute Python code on a running Jupyter kernel.

Options:
  -c CODE    Execute CODE passed as argument
  -i         Read code from standard input (can be multiline)
  -h, --help Show this help message

Examples:
  run_code.py -c "print('hello')"
  echo "print('hello')" | run_code.py -i
  run_code.py -i < script.py
"""
    print(help_text)

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print_help()
        sys.exit(0 if len(sys.argv) >= 2 else 1)

    if sys.argv[1] == "-c":
        if len(sys.argv) < 3:
            print("Error: -c requires code argument", file=sys.stderr)
            sys.exit(1)
        run_code(" ".join(sys.argv[2:]))
    elif sys.argv[1] == "-i":
        code = sys.stdin.read()
        if not code.strip():
            print("Error: No code provided on stdin", file=sys.stderr)
            sys.exit(1)
        run_code(code)
    else:
        print(f"Error: Unknown option '{sys.argv[1]}'", file=sys.stderr)
        print_help()
        sys.exit(1)
