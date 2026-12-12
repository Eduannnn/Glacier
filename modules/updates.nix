{ config, lib, pkgs, ... }:
let
  prefs = config.systemPreferences.resolved;
  backend = (import ../apps/package.nix {
    inherit pkgs;
    name = "nixos-user-settings";
    entry = ../apps/backend.py;
    files = [ ../apps/transactions.py ../apps/release_source.py ../apps/flatpak_updates.py ];
    tools = (with pkgs; [ coreutils curl nix openssl polkit procps systemd ]) ++ [ config.services.flatpak.package ];
  }).overrideAttrs (old: {
    postInstall = (old.postInstall or "") + ''
      wrapProgram "$out/bin/nixos-user-settings" \
        --set GLACIER_NIX_BUILD ${buildSystem}
    '';
  });
  buildSystem = pkgs.writeShellScript "glacier-build-system" ''
    set -eu
    export PATH=${lib.makeBinPath [ pkgs.coreutils pkgs.gnugrep pkgs.util-linux ]}:$PATH
    if [ "$(cat /sys/fs/selinux/enforce 2>/dev/null || :)" != 0 ] ||
      [ "$(findmnt -n -o FSTYPE -T /nix/store | tail -n 1)" != fuse ]; then
      exec ${config.nix.package}/bin/nix build "$@"
    fi

    # A private native mount keeps Nix's sandbox and leaves MetaFS visible
    # to the rest of the system. Use this only in experimental Permissive mode.
    exec unshare --mount --propagation private ${nativeBuild} "$@"
  '';
  nativeBuild = pkgs.writeShellScript "glacier-build-system-native" ''
    set -eu
    # A separate backing store mount would be hidden by the nonrecursive bind.
    if findmnt -n -o FSTYPE --mountpoint /nix/store | grep -qvx fuse; then
      echo "Cannot verify the backing filesystem for the MetaFS Nix store." >&2
      exit 1
    fi
    backing=$(mktemp -d /run/glacier-nix-build.XXXXXXXX)
    trap 'umount "$backing" 2>/dev/null || :; rmdir "$backing"' EXIT
    mount --bind /nix "$backing"
    test -x "$backing/store/${builtins.baseNameOf (toString config.nix.package)}/bin/nix"
    mount --bind "$backing/store" /nix/store
    mount -o remount,bind,nosuid,nodev /nix/store
    umount "$backing"
    rmdir "$backing"
    trap - EXIT
    exec ${config.nix.package}/bin/nix --store local build "$@"
  '';
  terminalUpdater = pkgs.writeShellScript "glacier-terminal-update" ''
    case "$#:$1" in
      1:update) exec ${lib.getExe backend} update-all --foreground ;;
      1:reset|1:cancel) exec ${lib.getExe backend} "$1" --foreground ;;
      2:patch|2:rollback|2:select-release-channel)
        exec ${lib.getExe backend} --foreground -- "$1" "$2"
        ;;
      *) exit 2 ;;
    esac
  '';
  steamUpdater = import ../apps/package.nix {
    inherit pkgs;
    name = "steamos-update";
    entry = ../apps/steam-update.py;
    files = [ ../apps/client.py ../apps/flatpak_updates.py ];
    tools = [ config.services.flatpak.package ];
  };
  firmwareCheck = pkgs.writeShellScript "steam-firmware-check" ''
    # Steam checks for Steam Deck firmware alongside the OS. This PC has no Deck firmware provider.
    [ "$#" -eq 1 ] && [ "$1" = check ]
  '';
  steamChannel = pkgs.writeShellScript "steam-update-channel" ''
    [ "$#" -eq 1 ] || exit 1
    exec ${lib.getExe steamUpdater} --channel "$1"
  '';
  steamUpdateHelpers = pkgs.runCommand "steam-update-helpers" { } ''
    mkdir -p "$out/bin/steamos-polkit-helpers"
    ln -s ${lib.getExe steamUpdater} "$out/bin/steamos-update"
    ln -s ${lib.getExe steamUpdater} "$out/bin/steamos-polkit-helpers/steamos-update"
    ln -s ${firmwareCheck} "$out/bin/steamos-polkit-helpers/jupiter-biosupdate"
    ln -s ${steamChannel} "$out/bin/steamos-select-branch"
    ln -s ${steamChannel} "$out/bin/steamos-polkit-helpers/steamos-select-branch"
  '';
  cli = (import ../apps/package.nix {
    inherit pkgs;
    name = "glss";
    entry = ../apps/glss.py;
    files = [ ../apps/client.py ../apps/flatpak_updates.py ];
    tools = (with pkgs; [ coreutils fzf polkit power-profiles-daemon systemd xdg-utils ]) ++ [ config.nix.package config.services.flatpak.package ];
  }).overrideAttrs {
    postInstall = ''
      substituteInPlace "$out/libexec/main.py" \
        --replace-fail '"glacier-terminal-update"' '"${terminalUpdater}"'
      ln -s glss "$out/bin/glacier"
      ln -s glss "$out/bin/gclr"
      ln -s glss "$out/bin/gslr"
      ln -s glss "$out/bin/glsr"
    '';
  };
  gui = import ../apps/package.nix {
    inherit pkgs;
    name = "system-preferences";
    entry = ../apps/settings.py;
    files = [ ../apps/client.py ../apps/recovery_dialog.py ];
    tools = [ pkgs.systemd ];
    gui = true;
  };
  updateNotification = import ../apps/package.nix {
    inherit pkgs;
    name = "glacier-update-notification";
    entry = ../apps/update-notification.py;
    files = [ ../apps/client.py ];
    tools = [ pkgs.libnotify ];
  };
  shortcut = pkgs.makeDesktopItem {
    name = "system-preferences";
    desktopName = "Glacier Settings";
    comment = "NixOS updates, startup preferences and recovery";
    exec = lib.getExe gui;
    icon = "glacier-launcher";
    categories = [ "System" "Settings" ];
  };
  policy = pkgs.writeTextDir "share/polkit-1/actions/org.nixos.user-settings.policy" ''
    <?xml version="1.0" encoding="UTF-8"?>
    <!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"
      "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
    <policyconfig>
      <action id="org.nixos.user-settings.manage">
        <description>Change the NixOS system generation</description>
        <message>Administrator authentication is required to change the NixOS system.</message>
        <defaults>
          <allow_any>no</allow_any>
          <allow_inactive>no</allow_inactive>
          <allow_active>auth_admin</allow_active>
        </defaults>
      </action>
      <action id="org.nixos.user-settings.terminal-update">
        <description>Manage Glacier from a terminal</description>
        <message>Administrator authentication is required to manage Glacier from this terminal.</message>
        <defaults>
          <allow_any>no</allow_any>
          <allow_inactive>auth_admin</allow_inactive>
          <allow_active>auth_admin</allow_active>
        </defaults>
        <annotate key="org.freedesktop.policykit.exec.path">${terminalUpdater}</annotate>
      </action>
      <action id="org.nixos.user-settings.steam-update">
        <description>Change the Glacier update channel from Steam</description>
        <defaults>
          <allow_any>no</allow_any>
          <allow_inactive>no</allow_inactive>
          <allow_active>no</allow_active>
        </defaults>
      </action>
      <action id="org.nixos.user-settings.install-signed-update">
        <description>Install updates from the configured Glacier channel in Steam</description>
        <defaults>
          <allow_any>no</allow_any>
          <allow_inactive>no</allow_inactive>
          <allow_active>no</allow_active>
        </defaults>
      </action>
    </policyconfig>
  '';
  sunshineShortcut = pkgs.makeDesktopItem {
    name = "sunshine-local-setup";
    desktopName = "Sunshine Setup";
    exec = "${lib.getExe' pkgs.xdg-utils "xdg-open"} https://localhost:47990";
    icon = "sunshine";
    categories = [ "Network" ];
  };
in {
  programs.steam.package = pkgs.steam.override {
    extraPkgs = _: [ steamUpdateHelpers ];
  };
  environment.systemPackages = [ backend cli gui shortcut policy ]
    ++ lib.optional prefs.sunshine sunshineShortcut;
  security.polkit.package = pkgs.polkit;
  security.polkit.adminIdentities = [ "unix-group:wheel" ];
  security.polkit.extraConfig = ''
    polkit.addRule(function(action, subject) {
      if ((action.id === "org.nixos.user-settings.steam-update" ||
           action.id === "org.nixos.user-settings.install-signed-update") &&
          subject.local && subject.active && subject.isInGroup("wheel")) {
        return polkit.Result.YES;
      }
    });
  '';

  systemd.sockets.nixos-user-settings = {
    description = "Restricted socket for NixOS Glacier Settings";
    wantedBy = [ "sockets.target" ];
    socketConfig = {
      ListenStream = "/run/nixos-user-settings/backend.sock";
      DirectoryMode = "0755";
      SocketMode = "0660";
      SocketUser = "root";
      SocketGroup = "wheel";
      RemoveOnStop = true;
    };
  };
  services.journald.storage = "persistent";
  systemd.services.glacier-boot-recovery = {
    description = "Reconcile Glacier boot generations before login";
    wantedBy = [ "graphical.target" ];
    before = [ "display-manager.service" "nixos-user-settings.service" ];
    after = [ "local-fs.target" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${lib.getExe backend} reconcile";
      StateDirectory = "user-settings";
      StateDirectoryMode = "0700";
      LogsDirectory = "glacier";
    };
  };
  systemd.services.nixos-user-settings = {
    description = "NixOS system preferences and boot recovery";
    wantedBy = [ "multi-user.target" ];
    requires = [ "nixos-user-settings.socket" ];
    after = [ "nixos-user-settings.socket" "local-fs.target" "nix-daemon.socket" ];
    wants = [ "nix-daemon.socket" ];
    serviceConfig = {
      ExecStart = "${lib.getExe backend} serve";
      StateDirectory = "user-settings";
      StateDirectoryMode = "0700";
      UMask = "0077";
      Restart = "on-failure";
      RestartSec = "5s";
    };
  };
  systemd.services.glacier-refresh-release = {
    description = "Check Glacier's configured release channel for a signed update";
    unitConfig.ConditionPathExists = "/etc/nixos/releases/public.pem";
    after = [ "network-online.target" "glacier-boot-recovery.service" ];
    wants = [ "network-online.target" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${lib.getExe backend} refresh-release";
    };
  };
  systemd.timers.glacier-refresh-release = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "2min";
      OnUnitInactiveSec = "1h";
    };
  };
  systemd.user.services.glacier-update-notification = {
    description = "Notify Plasma of an available Glacier update";
    partOf = [ "plasma-workspace.target" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = lib.getExe updateNotification;
      StateDirectory = "glacier-update-notification";
      StateDirectoryMode = "0700";
    };
  };
  systemd.user.timers.glacier-update-notification = {
    wantedBy = [ "plasma-workspace.target" ];
    partOf = [ "plasma-workspace.target" ];
    timerConfig = {
      OnActiveSec = "1min";
      OnUnitInactiveSec = "3min";
    };
  };

  systemd.services.nixos-user-settings-auto = lib.mkIf prefs.automaticUpdates {
    description = "Build and schedule a maintainer-tested NixOS release";
    after = [ "network-online.target" "nixos-user-settings.service" ];
    wants = [ "network-online.target" ];
    serviceConfig = {
      Type = "oneshot";
      Nice = 15;
      IOSchedulingClass = "idle";
      ExecStart = "${lib.getExe backend} automatic-update";
      UMask = "0077";
    };
  };
  systemd.timers.nixos-user-settings-auto = lib.mkIf prefs.automaticUpdates {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "hourly";
      RandomizedDelaySec = "20m";
      Persistent = false;
    };
  };

  services.sunshine = {
    enable = lib.mkDefault prefs.sunshine;
    autoStart = true;
    openFirewall = false;
    capSysAdmin = false;
    settings = lib.mkIf prefs.sunshine {
      upnp = "disabled";
      origin_web_ui_allowed = "pc";
    };
  };
  # Keep the host firewall backend when Sunshine is toggled so this stays a live change.
  networking.firewall = lib.mkIf prefs.sunshine {
    extraInputRules = lib.mkIf config.networking.nftables.enable ''
      ip saddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 } tcp dport { 47984, 47989, 48010 } accept
      ip saddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 } udp dport { 47998, 47999, 48000, 48002, 48010 } accept
    '';
    extraCommands = lib.mkIf (!config.networking.nftables.enable) ''
      for subnet in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16; do
        iptables -w -A nixos-fw -s "$subnet" -p tcp -m multiport --dports 47984,47989,48010 -j nixos-fw-accept
        iptables -w -A nixos-fw -s "$subnet" -p udp -m multiport --dports 47998,47999,48000,48002,48010 -j nixos-fw-accept
      done
    '';
  };
}
