import sys

from ipod_sync import devices


def main():
    args = sys.argv[1:]
    modes = {"classic": "ro", "nano": "ro" if "--dry-run" in args else "rw"}
    status = 1
    with devices.session("sync", modes, required=modes):
        status = devices.compose("sync", "run", "--rm", "copy", *args).returncode
    sys.exit(status)


if __name__ == "__main__":
    main()
