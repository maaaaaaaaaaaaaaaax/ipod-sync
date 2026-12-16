import os
import signal
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

MODELS = {"1260": "nano", "1261": "classic"}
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


def compose(capability, *command):
    environment = {**os.environ, "IPOD_UID": str(os.getuid()), "IPOD_GID": str(os.getgid())}
    file = PROJECT / "docker" / capability / "compose.yaml"
    return subprocess.run(["docker", "compose", "-f", str(file), *command], env=environment)


def mount(name, device, mode):
    if mode == "ro" and not sudo("blockdev", "--setro", disk_of(device), device):
        return False
    target = ROOT / name
    options = f"{mode},uid={os.getuid()},gid={os.getgid()},nosuid,nodev,noexec,utf8"
    return sudo("mkdir", "-p", str(target)) and sudo("mount", "-o", options, device, str(target))


def unmount(done):
    for name, device in done:
        if sudo("umount", str(ROOT / name)):
            sudo("eject", disk_of(device))
            print(f"The {name} is unmounted, you can unplug it.")
        else:
            print(f"Warning: could not unmount the {name}, do not unplug it yet.")


def pick_ipods(modes, required):
    if os.geteuid() == 0:
        sys.exit("Run without sudo; it asks for your password where needed.")
    if modes.get("classic", "ro") != "ro":
        sys.exit("The classic is only ever read.")
    found = find_ipods()
    for name in required:
        if name not in found:
            sys.exit(f"The {name} was not found. Plug it in, in disk mode; it must be FAT32.")
    ipods = {name: device for name, device in found.items() if name in modes}
    if not ipods:
        sys.exit("No iPod found. Plug one in, in disk mode; it must be FAT32.")
    for name in found.keys() - ipods.keys():
        print(f"Leaving the {name} alone.")
    busy = [device for device in ipods.values() if mounted(device)]
    if busy:
        sys.exit(f"Already mounted: {', '.join(busy)}. Unmount first.")
    return ipods


def mount_all(ipods, modes, done):
    for name, device in ipods.items():
        if not mount(name, device, modes[name]):
            sys.exit(f"Mounting the {name} failed.")
        done.append((name, device))


def stop(capability, done):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    print("Stopping...")
    if compose(capability, "down", "--volumes").returncode != 0:
        sys.exit("Warning: the containers did not stop, the iPods stay mounted. Do not unplug.")
    unmount(done)


@contextmanager
def session(capability, modes, required=()):
    ipods = pick_ipods(modes, required)
    if compose(capability, "build", "-q").returncode != 0:
        sys.exit("Building the containers failed.")
    done = []
    try:
        mount_all(ipods, modes, done)
        yield sorted(ipods)
    except KeyboardInterrupt:
        sys.exit(130)
    finally:
        stop(capability, done)
