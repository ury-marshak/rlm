#!/usr/bin/env bash
set -e

print_help() {
    cat <<EOF
Usage: exec-cmd.sh [OPTION] [CODE]

Execute Python code on a running Jupyter kernel in the container.

Options:
  -c CODE    Execute CODE passed as argument
  -i         Read code from standard input (can be multiline)
  -h, --help Show this help message

Examples:
  exec-cmd.sh -c "print('hello')"
  echo "print('hello')" | exec-cmd.sh -i
  exec-cmd.sh -i < script.py
EOF
}

if [[ $# -lt 1 || "$1" == "-h" || "$1" == "--help" ]]; then
    print_help
    [[ $# -ge 1 ]] && exit 0 || exit 1
fi

if [[ "$1" == "-c" ]]; then
    shift
    if [[ $# -lt 1 ]]; then
        echo "Error: -c requires code argument" >&2
        exit 1
    fi
    colima nerdctl -- exec my-python-kernel python3 /app/run_code.py -c "$@"
elif [[ "$1" == "-i" ]]; then
    code=$(cat)
    if [[ -z "${code// }" ]]; then
        echo "Error: No code provided on stdin" >&2
        exit 1
    fi
    echo "$code" | colima nerdctl -- exec -i my-python-kernel python3 /app/run_code.py -i
else
    echo "Error: Unknown option '$1'" >&2
    print_help
    exit 1
fi
