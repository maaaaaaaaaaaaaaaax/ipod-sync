#!/usr/bin/env bash
# Mount both iPods, copy music from the Classic to the nano in Docker, unmount.
# Options are passed to copy_music.py, see README.md.
set -euo pipefail

SOURCE_ID=1261 # USB product id: iPod Classic
TARGET_ID=1260 # USB product id: iPod nano 2nd gen
SOURCE_DIR=/mnt/classic
TARGET_DIR=/mnt/nano
IMAGE=ipod-sync

die() { echo "Error: $*" >&2; exit 1; }

# Print the music partition of the Apple USB device with the given product id.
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

dry_run=false
for arg in "$@"; do [[ $arg == --dry-run ]] && dry_run=true; done

source_part=$(find_partition $SOURCE_ID) || die "iPod Classic not found. Is it plugged in?"
target_part=$(find_partition $TARGET_ID) || die "iPod nano not found. Is it plugged in? (lsusb -d 05ac:)"
for part in "$source_part" "$target_part"; do
    [[ -z $(lsblk -no MOUNTPOINTS "$part") ]] || die "$part is already mounted; unmount it first."
done
[[ $(lsblk -no FSTYPE "$target_part") == vfat ]] || die "the nano is Mac-formatted (HFS+), which is not supported."

docker build -q -t $IMAGE -f docker/Dockerfile . >/dev/null

mounted=()
cleanup() {
    local dir failed=0
    for dir in "${mounted[@]}"; do
        sudo umount "$dir" || { echo "WARNING: could not unmount $dir" >&2; failed=1; }
    done
    mounted=()
    return $failed
}
trap cleanup EXIT

sudo blockdev --setro "/dev/$(lsblk -no PKNAME "$source_part")" "$source_part"
sudo mkdir -p $SOURCE_DIR $TARGET_DIR

owner="uid=$(id -u),gid=$(id -g),nosuid,nodev,noexec"
sudo mount -o "ro,$owner" "$source_part" $SOURCE_DIR
mounted+=($SOURCE_DIR)
target_mode=rw
$dry_run && target_mode=ro
sudo mount -o "$target_mode,utf8,$owner" "$target_part" $TARGET_DIR
mounted+=($TARGET_DIR)

docker run --rm --init --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    -v "$SOURCE_DIR:/source:ro" -v "$TARGET_DIR:/target:$target_mode" \
    $IMAGE "$@"

cleanup
echo "Both iPods are unmounted. You can unplug them."
