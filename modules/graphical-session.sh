boot_id="$(cat /proc/sys/kernel/random/boot_id)"
state="${XDG_STATE_HOME:-$HOME/.local/state}/nixos-graphical-session/$boot_id"
(umask 077; mkdir -p "$state")
mode="$SESSION_DEFAULT"
if [[ -r /run/glacier-boot-recovery && ! -e "$state/recovery-entered" ]]; then
    touch "$state/recovery-entered" "$state/desktop"
fi
if [[ -e "$state/desktop" ]]; then
    mode=desktop
fi
if [[ -r "$state/request" ]]; then
    read -r requested < "$state/request" || requested=
    rm -f "$state/request"
    case "$requested" in
        gaming) mode=gaming; rm -f "$state/desktop" ;;
        desktop) mode=desktop; touch "$state/desktop" ;;
    esac
fi

if [[ "$mode" == gaming ]]; then
    export XDG_CURRENT_DESKTOP=gamescope XDG_SESSION_DESKTOP=gamescope
    if [[ -d "$HOME/.steam/root/config" ]]; then
        movies="$HOME/.steam/root/config/uioverrides/movies"
        if mkdir -p -- "$movies" && [[ ! -e "$movies/glacier-startup.webm" && ! -L "$movies/glacier-startup.webm" ]]; then
            ln -s -T -- /run/current-system/sw/share/glacier/glacier-startup.webm "$movies/glacier-startup.webm" || true
        fi
    fi
    systemd-cat --identifier=steam-gaming-mode "$STEAM_GAMESCOPE" || true
    if [[ -r "$state/request" ]]; then
        exit 0
    fi
    touch "$state/desktop"
    timeout 8 steam -shutdown || true
    echo "Gaming Mode exited. Opening Plasma. See journalctl -t steam-gaming-mode." >&2
fi

export XDG_CURRENT_DESKTOP=KDE XDG_SESSION_DESKTOP=KDE
# The user manager can survive Gaming Mode. Re-activate the portal on demand
# after Plasma imports its display environment.
systemctl --user stop xdg-desktop-portal.service || true
"$RESTORE_GAMEMODE_SHORTCUT" >/dev/null || true
exec "$PLASMA_WAYLAND"
