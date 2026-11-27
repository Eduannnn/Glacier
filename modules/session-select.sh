case "${1:-}" in
    desktop|plasma|plasma-wayland|plasmawayland|plasma-x11|plasma-wayland-persistent) target=desktop ;;
    gamescope|steam) target=gaming ;;
    *) echo "Choose desktop or gamescope." >&2; exit 2 ;;
esac

boot_id="$(cat /proc/sys/kernel/random/boot_id)"
state="${XDG_STATE_HOME:-$HOME/.local/state}/nixos-graphical-session/$boot_id"
(umask 077; mkdir -p "$state")
selection="$(mktemp "$state/request.XXXXXXXX")"
printf '%s\n' "$target" > "$selection"
mv -fT "$selection" "$state/request"

if [[ "$target" == desktop ]]; then
    if ! steam -shutdown; then
        rm -f "$state/request"
        exit 1
    fi
else
    if pgrep -u "$(id -u)" -x steam >/dev/null; then
        steam -shutdown || true
        for _ in {1..30}; do
            pgrep -u "$(id -u)" -x steam >/dev/null || break
            sleep 1
        done
        if pgrep -u "$(id -u)" -x steam >/dev/null; then
            rm -f "$state/request"
            echo "Exit Steam in Desktop Mode before switching sessions." >&2
            exit 1
        fi
    fi
    if ! qdbus org.kde.Shutdown /Shutdown logout; then
        rm -f "$state/request"
        exit 1
    fi
fi
