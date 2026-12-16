#!/usr/bin/env bash
# Scan the iPod Classic for malware with ClamAV in Docker. The iPod is only read.
set -euo pipefail

SOURCE_ID=1261 # USB product id: iPod Classic
SOURCE_DIR=/mnt/classic
IMAGE=ipod-scan
DEFINITIONS=ipod-scan-definitions # Docker volume

die() { echo "Error: $*" >&2; exit 1; }

find_partition() {
    local dev props
    for dev in $(lsblk -lnpo NAME,TYPE | awk '$2 == "part" {print $1}'); do
        props=$(udevadm info -q property -n "$dev")
        grep -qx 'ID_VENDOR_ID=05ac' <<<"$props" || continue
        grep -qx "ID_MODEL_ID=$1" <<<"$props" || continue
        grep -qxE 'ID_FS_TYPE=(vfat|hfsplus)' <<<"$props" || continue
        echo "$dev"
        return 0
    done
    return 1
}

[[ $EUID -ne 0 ]] || die "run without sudo; the script asks for it where needed."
cd "$(dirname "$(readlink -f "$0")")"

part=$(find_partition $SOURCE_ID) || die "iPod Classic not found. Is it plugged in?"
[[ -z $(lsblk -no MOUNTPOINTS "$part") ]] || die "$part is already mounted (is sync.sh still running?)."

docker build -q -t $IMAGE docker/scan >/dev/null

echo "Updating virus definitions..."
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp -v $DEFINITIONS:/var/lib/clamav \
    $IMAGE freshclam --config-file=/app/freshclam.conf

mkdir -p reports

mounted=false
cleanup() {
    $mounted || return 0
    mounted=false
    sudo umount $SOURCE_DIR || { echo "WARNING: could not unmount $SOURCE_DIR" >&2; return 1; }
}
trap cleanup EXIT

sudo blockdev --setro "/dev/$(lsblk -no PKNAME "$part")" "$part"
sudo mkdir -p $SOURCE_DIR
sudo mount -o "ro,uid=$(id -u),gid=$(id -g),nosuid,nodev,noexec,utf8" "$part" $SOURCE_DIR
mounted=true

echo "Scanning. Only findings are printed, so long silences are normal."
status=0
docker run --rm --init --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    --tmpfs /tmp:size=3g,mode=1777 \
    -v $DEFINITIONS:/var/lib/clamav:ro -v "$SOURCE_DIR:/source:ro" -v "$PWD/reports:/reports" \
    $IMAGE bash /app/scan-inside.sh || status=$?

cleanup
echo "The Classic is unmounted."
exit $status
