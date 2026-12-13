"""The parent assigns our lifetime boundary before releasing stdin (the gate)."""
import subprocess
import sys


def main():
    payload = sys.stdin.buffer.read()
    # No grandchildren can exist before the parent has assigned our Job Object.
    child = subprocess.Popen(sys.argv[1:], stdin=subprocess.PIPE)
    child.communicate(payload)
    return child.returncode


if __name__ == "__main__":
    sys.exit(main())
