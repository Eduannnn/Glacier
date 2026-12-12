{ config, lib, pkgs, ... }:
let
  preferences = config.systemPreferences.resolved;
  user = config.systemPreferences.installation.username;
  selector = pkgs.writeShellApplication {
    name = "steamos-session-select";
    runtimeInputs = with pkgs; [ coreutils procps kdePackages.qttools ];
    text = builtins.readFile ./session-select.sh;
  };
  restoreShortcut = pkgs.writeShellApplication {
    name = "restore-gamemode-shortcut";
    runtimeInputs = with pkgs; [ coreutils xdg-user-dirs ];
    text = ''
      desktop="$(xdg-user-dir DESKTOP)"
      if [[ "$desktop" == "$HOME" || "$desktop" != /* ]]; then
        desktop="$HOME/Desktop"
      fi
      mkdir -p -- "$desktop"
      destination="$desktop/Return to Gaming Mode.desktop"
      if [[ ! -e "$destination" && ! -L "$destination" ]]; then
        temporary="$(mktemp -- "$desktop/.gaming-mode.XXXXXXXX")"
        trap 'rm -- "$temporary"' EXIT
        install -m 0755 ${shortcut}/share/applications/return-to-gaming-mode.desktop "$temporary"
        ln -T -- "$temporary" "$destination"
      fi
      printf "%s\n" "$destination"
    '';
  };
  startupMovie = pkgs.runCommand "glacier-steam-startup" {
    nativeBuildInputs = [ pkgs.librsvg pkgs.ffmpeg-headless ];
  } ''
    mkdir -p "$out/share/glacier"
    rsvg-convert --keep-aspect-ratio --width 220 --height 220 ${./glacier-icon.svg} -o logo.png
    ffmpeg -v error -f lavfi -i 'color=c=0x0b151f:s=1280x720:r=30' -loop 1 -i logo.png \
      -filter_complex '[0:v][1:v]overlay=(W-w)/2:(H-h)/2,fade=in:0:12,fade=out:48:12' \
      -t 2 -an -c:v libvpx-vp9 -pix_fmt yuv420p "$out/share/glacier/glacier-startup.webm"
  '';
  gamescope = config.programs.steam.gamescopeSession;
  gameMode = pkgs.writeShellScript "glacier-steam-gamescope" ''
    export PATH=${lib.makeBinPath [ config.programs.steam.package config.programs.gamescope.package ]}:$PATH
    ${lib.concatStringsSep "\n" (lib.mapAttrsToList (key: value: "export ${key}=${value}") gamescope.env)}
    exec gamescope --steam ${toString gamescope.args} -- ${gameModeClient} ${toString gamescope.steamArgs}
  '';
  gameModeClient = pkgs.writeShellScript "glacier-gaming-session-client" ''
    # Start inside Gamescope so the agent inherits its Xwayland display and
    # the same login session as Steam. Plasma runs its own agent.
    QT_QPA_PLATFORM=xcb ${pkgs.kdePackages.polkit-kde-agent-1}/libexec/polkit-kde-authentication-agent-1 &
    agent=$!
    trap 'kill "$agent" 2>/dev/null || true; wait "$agent" 2>/dev/null || true' EXIT
    steam "$@"
  '';
  dispatcher = pkgs.writeShellApplication {
    name = "graphical-session";
    runtimeInputs = with pkgs; [ coreutils systemd procps ];
    text = ''
      export STEAM_GAMESCOPE=${gameMode}
      export SESSION_DEFAULT=${lib.escapeShellArg preferences.defaultSession}
      export RESTORE_GAMEMODE_SHORTCUT=${lib.getExe restoreShortcut}
      export PLASMA_WAYLAND=${lib.getExe' pkgs.kdePackages.plasma-workspace "startplasma-wayland"}
    '' + builtins.readFile ./graphical-session.sh;
  };
  session = (pkgs.writeTextDir "share/wayland-sessions/graphical-session.desktop" ''
    [Desktop Entry]
    Name=Gaming / Desktop
    Exec=${lib.getExe dispatcher}
    Type=Application
  '').overrideAttrs (_: { passthru.providedSessions = [ "graphical-session" ]; });
  shortcut = pkgs.makeDesktopItem {
    name = "return-to-gaming-mode";
    desktopName = "Return to Gaming Mode";
    exec = "/run/current-system/sw/bin/steamos-session-select gamescope";
    icon = "steam";
    categories = [ "Game" ];
  };
in {
  # Favor I/O latency during concurrent reads and writes, when the kernel offers Kyber.
  boot.kernelModules = [ "kyber-iosched" ];
  # The initrd module loader keeps its completed state after switch-root.
  # Load the virtual controller driver before Steam starts in either session.
  boot.initrd.kernelModules = [ "uinput" ];
  # Run before systemd applies the active seat's device ACLs.
  services.udev.packages = [
    (pkgs.writeTextDir "lib/udev/rules.d/61-glacier-switch-pro.rules" ''
      SUBSYSTEM=="hidraw", ATTRS{idVendor}=="057e", ATTRS{idProduct}=="2069", TAG+="uaccess"
    '')
  ];
  services.udev.extraRules = ''
    ACTION=="add|change", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", KERNEL=="sd*|nvme*", ATTR{queue/rotational}=="0", ATTR{queue/scheduler}=="*kyber*", ATTR{queue/scheduler}="kyber"
  '';

  programs.gamescope.package = pkgs.gamescope.overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [
      # Report fullscreen state changes to XWayland clients waiting for them.
      (pkgs.fetchurl {
        url = "https://github.com/ValveSoftware/gamescope/commit/5f071dcc60d8f96b0ef80f7c5ef5d181a6309ff9.patch";
        hash = "sha256-tIBv65qyyYCgEDK7rMCtnR/8pUFCO4ZeJTVBbOLtfvc=";
      })
      # A locked Xwayland pointer can commit cursor hints at mouse polling rate.
      ./gamescope-pointer-commits.patch
    ];
  });

  programs.steam = {
    enable = true;
    gamescopeSession = {
      enable = true;
      args = [ "--backend" "drm" "--xwayland-count" "2" "--mangoapp" ]
        ++ lib.optional preferences.adaptiveSync "--adaptive-sync";
      steamArgs = [
        "-gamepadui" "-steamos3" "-steampal" "-pipewire-dmabuf"
        # Check Decky's active configuration on launch so toggling it leaves SDDM alone.
        ''$(if [ -f /etc/systemd/system/decky-loader.service ]; then printf '%s' -cef-enable-debugging; fi)''
      ];
      env = {
        STEAM_USE_MANGOAPP = "1";
        STEAM_MULTIPLE_XWAYLANDS = "1";
        STEAM_GAMESCOPE_FANCY_SCALING_SUPPORT = "1";
      } // lib.optionalAttrs preferences.adaptiveSync {
        STEAM_GAMESCOPE_VRR_SUPPORTED = "1";
      };
    };
  };
  services.displayManager = {
    sddm = {
      enable = true;
      wayland.enable = true;
      autoLogin.relogin = preferences.autoLogin;
    };
    autoLogin = { enable = preferences.autoLogin; inherit user; };
    defaultSession = "graphical-session";
    sessionPackages = [ session ];
  };
  environment.systemPackages = [ selector shortcut restoreShortcut startupMovie pkgs.mangohud ];
}
