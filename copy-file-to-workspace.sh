#!/usr/bin/env bash
set -e

print_help() {
    cat <<EOF
Usage: copy-file-to-workspace.sh [OPTIONS] SOURCE [DEST]

Copy a file or directory to the running container.

Arguments:
  SOURCE     Local file or directory path to copy
  DEST       Destination path in container (default: /workspace)

Options:
  -h, --help Show this help message

Examples:
  copy-file-to-workspace.sh myfile.txt
  copy-file-to-workspace.sh myfile.txt /app/myfile.txt
  copy-file-to-workspace.sh ./data /workspace/data
EOF
}

if [[ "$1" == "-h" || "$1" == "--help" ]]; then
    print_help
    exit 0
fi

if [[ $# -lt 1 ]]; then
    echo "Error: SOURCE argument required" >&2
    print_help
    exit 1
fi

SOURCE="$1"
DEST="${2:-/workspace}"

if [[ ! -e "$SOURCE" ]]; then
    echo "Error: Source file or directory '$SOURCE' does not exist" >&2
    exit 1
fi

# Check if container is running
if ! colima nerdctl -- ps --filter "name=my-python-kernel" --filter "status=running" | grep -q my-python-kernel; then
    echo "Error: Container 'my-python-kernel' is not running" >&2
    echo "Start it first with: ./start-container.sh" >&2
    exit 1
fi

echo "Copying '$SOURCE' to container at '$DEST'..."
colima nerdctl -- cp "$SOURCE" my-python-kernel:"$DEST"
echo "Copy completed successfully"
