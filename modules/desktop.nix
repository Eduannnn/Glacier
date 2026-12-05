{ config, lib, pkgs, ... }:
let
  # Use Glacier's nixpkgs revision for Helium's runtime libraries and Qt.
  # Keep the browser's source pin separate from the OTA's nixpkgs-only lock.
  heliumFlake = builtins.getFlake "github:schembriaiden/helium-browser-nix-flake/77fc1936850b4cf2f10275bbbbe237b445e32d55?narHash=sha256-LoAUS%2BcHY3js9oXsEUY6C105Ky%2BuSOu%2BXAWAL8lo%2BHc%3D";
  heliumOutputs = (import "${heliumFlake.outPath}/flake.nix").outputs {
    self = heliumFlake;
    nixpkgs = pkgs.path;
    inherit (heliumFlake.inputs) utils;
  };
  helium = heliumOutputs.packages.${pkgs.stdenv.hostPlatform.system}.helium;

  recoveryNotice = pkgs.writeShellScript "glacier-recovery-notice" ''
    test -r /run/glacier-boot-recovery || exit 0
    state="''${XDG_STATE_HOME:-$HOME/.local/state}/nixos-graphical-session/$(cat /proc/sys/kernel/random/boot_id)"
    mkdir -p "$state"
    mkdir "$state/recovery-notified" 2>/dev/null || exit 0
    exec /run/current-system/sw/bin/system-preferences --boot-recovery
  '';
  launcherIcon = pkgs.writeShellScript "glacier-plasma-launcher-icon" ''
    exec ${lib.getExe' pkgs.kdePackages.qttools "qdbus"} \
      org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript \
      "$(${pkgs.coreutils}/bin/cat ${./glacier-launcher-icon.js})"
  '';
  glacierAppearance = pkgs.runCommand "glacier-plasma-appearance" { } ''
    wallpaper="$out/share/wallpapers/Glacier"
    theme="$out/share/plasma/look-and-feel/org.glacier.desktop"
    mkdir -p "$wallpaper/contents/images" "$theme"
    base64 --decode ${./glacier-wallpaper.jpg.b64} > "$wallpaper/contents/images/1672x941.jpg"
    printf '%s\n' '{"KPlugin":{"Id":"Glacier","Name":"Glacier"}}' > "$wallpaper/metadata.json"

    cp -r ${pkgs.kdePackages.plasma-workspace}/share/plasma/look-and-feel/org.kde.breezedark.desktop/contents "$theme/"
    chmod u+w "$theme/contents/defaults" "$theme/contents/layouts/org.kde.plasma.desktop-layout.js"
    printf '\n' >> "$theme/contents/layouts/org.kde.plasma.desktop-layout.js"
    cat ${./glacier-launcher-icon.js} >> "$theme/contents/layouts/org.kde.plasma.desktop-layout.js"
    cat >> "$theme/contents/layouts/org.kde.plasma.desktop-layout.js" <<'JS'
    for (const panel of panels()) {
        for (const widget of panel.widgets("org.kde.plasma.icontasks")) {
            widget.currentConfigGroup = ["General"];
            const launchers = widget.readConfig("launchers", "preferred://browser,preferred://filemanager");
            const bazaar = "applications:io.github.kolunmi.Bazaar.desktop";
            if (!launchers.split(",").includes(bazaar)) {
                widget.writeConfig("launchers", launchers ? launchers + "," + bazaar : bazaar);
            }
        }
    }
    JS
    mkdir -p "$out/share/icons/hicolor/scalable/apps"
    cp ${./glacier-icon.svg} "$out/share/icons/hicolor/scalable/apps/glacier-launcher.svg"
    sed 's/viewBox="0 0 165 140"/viewBox="-24 -36.5 213 213"/' ${./glacier-icon.svg} > "$out/share/icons/hicolor/scalable/apps/glacier-kickoff.svg"
    substituteInPlace "$theme/contents/defaults" --replace-fail 'Image=Next' 'Image=Glacier'
    printf '%s\n' '{"KPackageStructure":"Plasma/LookAndFeel","KPlugin":{"Id":"org.glacier.desktop","Name":"Glacier"}}' > "$theme/metadata.json"
  '';
in {
  services.desktopManager.plasma6 = {
    enable = true;
    enableQt5Integration = false;
  };
  environment.etc."xdg/kdeglobals".text = ''
    [General]
    ColorScheme=BreezeDark

    [KDE]
    LookAndFeelPackage=org.glacier.desktop
  '';

  environment.etc."xdg/autostart/glacier-recovery-notice.desktop".text = ''
    [Desktop Entry]
    Type=Application
    Name=Glacier boot recovery
    Exec=${recoveryNotice}
    OnlyShowIn=KDE;
  '';

  # KDE bug 522477: a crash during session teardown can activate DrKonqi
  # before a graphical session exists, making the crash reporter itself abort.
  systemd.user.units."drkonqi-coredump-launcher@.service" = {
    overrideStrategy = "asDropin";
    text = ''
      [Unit]
      Requisite=graphical-session.target
    '';
  };

  # Keep the upstream Plasma shell in one package so the locker can validate its QML paths.
  systemd.user.services.glacier-plasma-launcher-icon = {
    description = "Set the Glacier launcher icon on existing Plasma panels";
    after = [ "plasma-plasmashell.service" ];
    wantedBy = [ "plasma-workspace.target" ];
    partOf = [ "plasma-workspace.target" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = launcherIcon;
    };
  };

  services.flatpak.enable = true;
  systemd.services.glacier-flathub = {
    description = "Configure Flathub for Glacier";
    wantedBy = [ "multi-user.target" ];
    after = [ "network.target" ];
    startLimitIntervalSec = 0;
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      Restart = "on-failure";
      RestartSec = "60s";
      TimeoutStartSec = "90s";
      ExecStart = "${config.services.flatpak.package}/bin/flatpak remote-add --system --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo";
    };
  };
  systemd.services.glacier-protonup-qt = {
    description = "Preinstall ProtonUp-Qt from Flathub";
    wantedBy = [ "multi-user.target" ];
    wants = [ "glacier-flathub.service" ];
    after = [ "glacier-flathub.service" ];
    startLimitIntervalSec = 0;
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      Restart = "on-failure";
      RestartSec = "60s";
      TimeoutStartSec = "15min";
    };
    script = ''
      flatpak=${config.services.flatpak.package}/bin/flatpak
      if "$flatpak" info --system net.davidotek.pupgui2 >/dev/null 2>&1; then
        exit 0
      fi
      exec "$flatpak" install --system --noninteractive flathub net.davidotek.pupgui2
    '';
  };
  programs.kde-pim.enable = false;
  xdg.mime.defaultApplications = lib.genAttrs [
    "application/xhtml+xml"
    "text/html"
    "x-scheme-handler/http"
    "x-scheme-handler/https"
  ] (_: "helium.desktop");

  # The installer evaluates the installed configuration again, including offline.
  system.build.glacierHeliumSources = [
    heliumFlake.outPath
    heliumFlake.inputs.utils.outPath
    heliumFlake.inputs.utils.inputs.systems.outPath
  ];

  environment.plasma6.excludePackages = with pkgs.kdePackages; [
    elisa
    kate
    khelpcenter
    plasma-workspace-wallpapers
  ];
  environment.systemPackages = [ glacierAppearance helium ] ++ (with pkgs; [
    bazaar
    kdePackages.dolphin
    kdePackages.konsole
    kdePackages.systemsettings
  ]) ++ lib.optional config.systemPreferences.resolved.lutris pkgs.lutris
     ++ lib.optional config.systemPreferences.resolved.vlc pkgs.vlc;
}
