import argparse
import sys

from ipod_sync import devices


def main():
    parser = argparse.ArgumentParser(description="Check that the files on the iPods are audio.")
    parser.add_argument("--ipod", choices=sorted(devices.MODELS.values()))
    args = parser.parse_args()
    names = [args.ipod] if args.ipod else sorted(devices.MODELS.values())
    (devices.PROJECT / "reports").mkdir(exist_ok=True)
    status = 2
    with devices.session("scan", dict.fromkeys(names, "ro"), required=names if args.ipod else ()):
        status = devices.compose("scan", "run", "--rm", "scan").returncode
    sys.exit(status)


if __name__ == "__main__":
    main()
