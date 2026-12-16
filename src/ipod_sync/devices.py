import os
import signal
import subprocess
import sys
from pathlib import Path

MODELS = {"1260": "nano"}
ROOT = Path("/mnt/ipods")
PROJECT = Path(__file__).resolve().parents[2]


def output(*command):
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def sudo(*command):
    return subprocess.run(["sudo", *command]).returncode == 0


def properties(device):
    lines = output("udevadm", "info", "-q", "property", "-n", device).splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


def find_ipods():
    found = {}
    for line in output("lsblk", "-lnpo", "NAME,TYPE").splitlines():
        device, kind = line.split()
        if kind != "part":
            continue
        props = properties(device)
        if props.get("ID_VENDOR_ID") != "05ac" or props.get("ID_FS_TYPE") != "vfat":
            continue
        if props.get("ID_MODEL_ID") in MODELS:
            found[MODELS[props["ID_MODEL_ID"]]] = device
    return found


def mounted(device):
    return bool(output("lsblk", "-no", "MOUNTPOINTS", device).strip())


def disk_of(device):
    return "/dev/" + output("lsblk", "-no", "PKNAME", device).strip()


def compose(*command):
    environment = {**os.environ, "IPOD_UID": str(os.getuid()), "IPOD_GID": str(os.getgid())}
    return subprocess.run(["docker", "compose", *command], cwd=PROJECT, env=environment)


def update_definitions():
    print("Updating virus definitions...")
    subprocess.run(["docker", "build", "-q", "-t", "ipod-scan", "docker/scan"], cwd=PROJECT)
    command = ["docker", "run", "--rm", "--read-only", "--cap-drop", "ALL"]
    command += ["--security-opt", "no-new-privileges", "--tmpfs", "/tmp"]
    command += ["-v", "ipod-scan-definitions:/var/lib/clamav"]
    command += ["ipod-scan", "freshclam", "--config-file=/app/freshclam.conf"]
    if subprocess.run(command).returncode != 0:
        print("Warning: could not update the virus definitions, using the old ones.")


def mount(ipods, done):
    options = f"rw,uid={os.getuid()},gid={os.getgid()},nosuid,nodev,noexec,utf8"
    for name, device in ipods.items():
        target = ROOT / name
        if not (sudo("mkdir", "-p", str(target)) and sudo("mount", "-o", options, device, target)):
            break
        done.append((target, device))


def unmount(done):
    for target, device in done:
        if sudo("umount", str(target)):
            sudo("eject", disk_of(device))
            print(f"{target.name} is unmounted, you can unplug it.")
        else:
            print(f"Warning: could not unmount {target}, do not unplug it yet.")


def main():
    if os.geteuid() == 0:
        sys.exit("Run without sudo; it asks for your password where needed.")
    if not (PROJECT / ".env").exists():
        sys.exit("Missing .env: copy .env.example and fill in the bot token and your user ID.")
    ipods = find_ipods()
    if not ipods:
        sys.exit("No iPod found. Plug one in (the nano in disk mode).")
    busy = [device for device in ipods.values() if mounted(device)]
    if busy:
        sys.exit(f"Already mounted: {', '.join(busy)}. Unmount first.")
    update_definitions()
    if compose("build", "-q").returncode != 0:
        sys.exit("Building the containers failed.")
    done = []
    try:
        mount(ipods, done)
        if len(done) == len(ipods):
            print(f"Writing to: {', '.join(ipods)}. Press Ctrl+C to stop.")
            compose("up", "--abort-on-container-exit")
        else:
            print("Mounting failed.")
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        print("Stopping...")
        if compose("down", "--volumes").returncode == 0:
            unmount(done)
        else:
            print("Warning: the containers did not stop, the iPods stay mounted. Do not unplug.")


if __name__ == "__main__":
    main()
