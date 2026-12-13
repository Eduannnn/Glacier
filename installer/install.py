"""Prepare one explicitly selected UEFI target, then run nixos-install."""
import errno
import fcntl
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from preferences import FIELDS, decode, validate

SOURCE = Path("/etc/installation-source")
NIXPKGS = Path("/etc/installation-nixpkgs")
DEVICE_FIELDS = "PATH,TYPE,MODEL,SIZE,SERIAL,WWN,MAJ:MIN,RO,RM,MOUNTPOINTS,TRAN,FSTYPE,PARTN,PARTLABEL,PARTTYPE,LABEL,UUID,PARTUUID"


def run(*args, **kwargs):
    print(f"Running {args[0]}", flush=True)
    return subprocess.run(args, check=True, **kwargs)


def output(*args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          text=True, **kwargs).stdout


def walk(device):
    yield device
    for child in device.get("children", []):
        yield from walk(child)


def describe(disk):
    """Read the same device tree for the UI and the privileged recheck."""
    children = list(walk(disk))
    mounts = {mp for node in children for mp in node.get("mountpoints") or [] if mp}
    media = any(item.get("fstype") == "iso9660" for item in children) or any(
        mp == "/iso" or mp.startswith(("/iso/", "/run/initramfs/", "/run/iso/"))
        for mp in mounts)
    reason = ""
    if media:
        reason = "Live media · Locked"
    elif disk["ro"] or disk["type"] != "disk":
        reason = "Read-only"
    elif mounts or any(node["type"] not in {"disk", "part"} or
                       any((Path("/sys/dev/block") / node["maj:min"] / "holders").glob("*"))
                       for node in children):
        reason = "In use"
    elif not (disk["serial"] or disk["wwn"]):
        reason = "No hardware ID"
    elif disk["size"] < 24 * 1024 ** 3:
        reason = "Below 24 GiB"
    # Include kernel disk sequence and partition identities in the snapshot.
    # A replacement or a repartition between scan and install invalidates it.
    sequence = Path("/sys/dev/block") / disk["maj:min"] / "diskseq"
    identity = {key: disk[key] for key in ("path", "model", "size", "serial", "wwn", "maj:min", "rm")}
    identity["sequence"] = sequence.read_text().strip() if sequence.exists() else None
    identity["layout"] = [{k: item.get(k) for k in ("path", "size", "partuuid", "uuid", "fstype")}
                          for item in children]
    parts = []
    colors = ["#bca0fa", "#77d4f3", "#71d9ae", "#ffc688", "#f0a5c3"]
    for item in children:
        if item["type"] != "part" and not (len(children) == 1 and item.get("fstype")):
            continue
        kind = (item.get("parttype") or "").lower()
        number = item.get("partn") or 1
        name = {"c12a7328-f81f-11d2-ba4b-00a0c93ec93b": "Startup files",
                "de94bba4-06d1-4d40-a16a-bfd50179d6ac": "Recovery tools"}.get(kind)
        parts.append(dict(name=name or item.get("label") or item.get("partlabel") or f"Partition {number}",
                          path=item["path"], number=number, mb=item["size"]/1e6,
                          format=(item.get("fstype") or "Unknown").upper(),
                          color=colors[len(parts) % len(colors)]))
    if not parts:
        parts.append(dict(name="No partitions detected", number=0, mb=disk["size"]/1e6,
                          format="", color="#768391"))
    transport = (disk.get("tran") or "disk").upper()
    return dict(identity=identity, model=disk["model"] or "Storage device",
                path=Path(disk["path"]).name, mb=disk["size"]/1e6, connection=transport,
                external=transport == "USB" or bool(disk["rm"]), media=media,
                system=reason or ("Partitioned" if parts[0]["number"] else "No partitions"),
                protectedMedia=bool(reason), parts=parts)


def inventory():
    rows = json.loads(output("lsblk", "--json", "--bytes", "--tree", "--output", DEVICE_FIELDS))
    result = []
    for disk in rows["blockdevices"]:
        if disk["type"] not in ("disk", "rom") or not disk["size"]:
            continue
        if stat.S_ISBLK(os.stat(disk["path"]).st_mode):
            result.append(describe(disk))
    return sorted(result, key=lambda row: (row["external"], row["path"]))


def disks():
    return {row["identity"]["path"]: row["identity"] for row in inventory()
            if not row["protectedMedia"]}


def stage(message):
    print("GLACIER_STAGE " + message, flush=True)


def detect_graphics():
    controllers = []
    for dev in Path("/sys/bus/pci/devices").glob("*"):
        if not (dev / "class").read_text().strip().startswith("0x03"):
            continue
        controllers.append(((dev / "vendor").read_text().strip(), (dev / "device").read_text().strip()))
    nvidia = [int(device, 16) for vendor, device in controllers if vendor == "0x10de"]
    if not nvidia:
        return "mesa"
    # Turing IDs are typically 0x1e00–0x21ff. Later generations also use
    # 0x22xx–0x31xx. For unfamiliar IDs leave selection to the installer user.
    if all(0x1E00 <= device <= 0x31FF for device in nvidia):
        return "nvidia-open"
    if all(0x1340 <= device <= 0x1DFF for device in nvidia):
        return "nvidia-proprietary"
    return "mesa"


def partitions(target):
    result = json.loads(output(
        "lsblk", "--json", "--tree", "--paths", "--output", "PATH,PARTN", target,
    ))
    parts = {str(row["partn"]): row["path"] for row in walk(result["blockdevices"][0]) if row["partn"] is not None}
    if set(parts) != {"1", "2"}:
        raise ValueError("The new EFI and root partitions did not appear on the selected disk.")
    return parts


def install(request):
    if os.geteuid() != 0 or not SOURCE.is_dir() or not Path("/sys/firmware/efi/efivars").is_dir():
        raise ValueError("Run installation from the live USB in UEFI mode.")
    stage("Checking the selected drive…")
    expected = request["disk"]
    target = expected["path"]
    if request["confirm"] != f"ERASE {Path(target).name}":
        raise ValueError("The disk confirmation did not match.")
    if disks().get(target) != expected:
        raise ValueError("The selected disk changed or is in use. Refresh the disk list.")
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", request["username"]):
        raise ValueError("Use a lowercase username starting with a letter.")
    if request["username"] in {entry.pw_name for entry in pwd.getpwall()} or request["username"].startswith("systemd-"):
        raise ValueError("This username is reserved. Choose another username.")
    password = request["password"]
    if not isinstance(password, str) or not 8 <= len(password) <= 256 or "\n" in password or "\x00" in password:
        raise ValueError("Use a password of 8 to 256 characters.")
    settings = validate({key: request[key] for key in ("hostname", "timezone", "locale", "keyboard", "autoLogin")}
                        | {"decky": request.get("decky", False),
                           "swapGiB": request.get("swapGiB", FIELDS["swapGiB"]["default"])})
    graphics = request["graphics"]
    if graphics == "auto":
        graphics = detect_graphics()
    if graphics not in FIELDS["graphicsDriver"]["enum"][1:]:
        raise ValueError("Choose a supported graphics profile.")
    hashed = output("openssl", "passwd", "-6", "-stdin", input=password + "\n").strip()

    # Keep an installer-wide lock and do the final identity check immediately
    # before passing the device to the partitioning tool.
    with open("/run/nixos-gaming-install.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno == errno.EAGAIN:
                raise ValueError("Another installation is already running.") from None
            raise
        if disks().get(target) != expected:
            raise ValueError("The selected disk changed or is in use.")
        with tempfile.TemporaryDirectory(prefix="nixos-install-", dir="/run") as mount_dir:
            write_system(target, Path(mount_dir), request["username"], hashed, settings, graphics)


def write_system(target, root, username, hashed, settings, graphics):
    print(f"Preparing confirmed target {target}", flush=True)
    stage("Creating partitions…")
    run("sgdisk", "--zap-all", target)
    run("sgdisk", "--new=1:0:+2G", "--typecode=1:ef00", "--change-name=1:NixOS EFI",
        "--new=2:0:0", "--typecode=2:8300", "--change-name=2:NixOS root", target)
    run("partprobe", target)
    run("udevadm", "settle")
    parts = partitions(target)
    esp, system = parts["1"], parts["2"]
    stage("Formatting the selected drive…")
    run("mkfs.fat", "-F", "32", esp)
    run("mkfs.ext4", "-F", system)
    run("mount", "-t", "ext4", system, str(root))
    try:
        (root / "boot").mkdir()
        run("mount", "-t", "vfat", esp, str(root / "boot"))
        stage("Preparing system configuration…")
        config = root / "etc/nixos"
        shutil.copytree(SOURCE, config, symlinks=True, ignore=shutil.ignore_patterns(
            ".git", ".github", "result*", "candidate-settings.json",
        ))
        for directory, subdirs, files in os.walk(config):
            os.chmod(directory, 0o755)
            for name in files:
                path = Path(directory) / name
                if not path.is_symlink():
                    os.chmod(path, 0o644)
        installation = dict(settings)
        installation.pop("schemaVersion")
        optional = {}
        if installation.pop("decky", False):
            optional["decky"] = True
        swap = installation.pop("swapGiB", FIELDS["swapGiB"]["default"])
        if swap != FIELDS["swapGiB"]["default"]:
            optional["swapGiB"] = swap
        if optional:
            (config / "candidate-settings.json").write_text(
                json.dumps(validate(optional)) + "\n"
            )
        installation.update(
            username=username, graphics=graphics,
            root="/dev/disk/by-uuid/" + output("blkid", "-o", "value", "-s", "UUID", system).strip(),
            esp="/dev/disk/by-uuid/" + output("blkid", "-o", "value", "-s", "UUID", esp).strip(),
        )
        installation_path = config / "installation.json"
        installation_path.write_text(json.dumps(installation, indent=2) + "\n")
        # The root-only initial password hash is outside both the flake and
        # Nix store. A runtime activation hook consumes it on first boot.
        secret = root / "var/lib/installation"
        secret.mkdir(mode=0o700, parents=True)
        os.chmod(secret, 0o700)
        password_file = secret / "password"
        with os.fdopen(os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as stream:
            stream.write(hashed + "\n")
        pin = decode((config / "flake.lock").read_bytes())["nodes"]["nixpkgs"]["locked"]
        cached_input = f"path:{NIXPKGS.resolve()}?" + urlencode({
            key: pin[key] for key in ("rev", "narHash", "lastModified")
        })
        stage("Building Glacier…")
        system_path = output(
            "nix", "build", "--no-link", "--print-out-paths", "--no-write-lock-file",
            "--override-input", "nixpkgs", cached_input,
            f"path:{config}#nixosConfigurations.installed.config.system.build.toplevel",
        ).strip()
        if not re.fullmatch(r"/nix/store/[a-z0-9]{32}-nixos-system-[^/\n]+", system_path):
            raise ValueError("The build did not return a NixOS system.")
        stage("Installing Glacier and the bootloader…")
        run("nixos-install", "--root", str(root), "--system", system_path, "--no-root-passwd",
            "--no-channel-copy")
        stage("Verifying the installation…")
        profile = root / "nix/var/nix/profiles/system"
        if not profile.is_symlink() or not (root / system_path.lstrip("/") / "init").exists():
            raise ValueError("The installed system profile could not be verified.")
        if not any((root / "boot/EFI").rglob("*.efi")):
            raise ValueError("The EFI bootloader could not be verified.")
        run("sync")
    finally:
        run("umount", "--recursive", str(root))
    print("Installation complete. Remove the USB when restarting.", flush=True)


def main():
    try:
        if sys.argv[1:] == ["inventory"]:
            print(json.dumps(inventory()))
        elif sys.argv[1:] == ["disks"]:
            print(json.dumps({"disks": list(disks().values()), "graphics": detect_graphics()}))
        elif sys.argv[1:] == ["install"]:
            data = sys.stdin.buffer.readline(65537)
            if len(data) > 65536:
                raise ValueError("Installer request is too large.")
            install(decode(data))
        else:
            raise ValueError("Expected disks or install.")
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"Installation stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
