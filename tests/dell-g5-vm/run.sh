#!/usr/bin/env bash
# Usage: run.sh SYSTEM BUSYBOX IASL CPIO QEMU PRODUCT desktop|gmode [ALIENWARE_WMI_KO]
set -euo pipefail
system=$1 busybox=$2 iasl=$3 cpio=$4 qemu=$5 product=$6 expected=$7 driver_override=${8:-}
fixture=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/root"/{bin,sys,proc,dev,modules}
cp "$fixture/init" "$tmp/root/init"
cp "$busybox" "$tmp/root/bin/busybox"
while IFS= read -r library; do
    install -D "$library" "$tmp/root$library"
done < <(ldd "$busybox" 2>/dev/null | awk '/=> \// {print $3} /^[[:space:]]*\// {print $1}')
chmod +x "$tmp/root/init"
for applet in cat insmod mount poweroff sleep; do
    ln -s busybox "$tmp/root/bin/$applet"
done
set -- "$system"/kernel-modules/lib/modules/*
test "$#" -eq 1
modules=$1
driver=$(grep -m1 '/alienware-wmi\.ko[^:]*:' "$modules/modules.dep")
order=0
for item in ${driver#*:} "${driver%%:*}"; do
    order=$(( order + 1 ))
    case "$item" in
        */alienware-wmi.ko*) replacement=$driver_override ;;
        *) replacement= ;;
    esac
    if [[ -n "$replacement" ]]; then
        cp "$replacement" "$tmp/root/modules/$order.ko"
    else
        xz -dc "$modules/$item" > "$tmp/root/modules/$order.ko"
    fi
done
(cd "$tmp/root" && find . -print0 | "$cpio" --null -o -H newc --quiet) > "$tmp/ramdisk"
"$iasl" -p "$tmp/fixture" "$fixture/fixture.asl" >/dev/null
timeout 50 "$qemu" -machine q35,accel=kvm:tcg -m 384 -smp 1 -nodefaults -no-reboot \
    -nographic -serial stdio -monitor none -nic none \
    -smbios "type=1,manufacturer=Dell Inc.,product=$product" \
    -acpitable "file=$tmp/fixture.aml" -kernel "$system/kernel" -initrd "$tmp/ramdisk" \
    -append "console=ttyS0 quiet panic=5 awcc_expect=$expected" > "$tmp/console"
cat "$tmp/console"
grep -q AWCC_TEST_PASSED "$tmp/console"
