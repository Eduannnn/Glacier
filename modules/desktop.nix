{ config, lib, pkgs, ... }:
let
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
    install -Dm644 ${./glacier-launcher-icon.js} "$out/share/plasma/shells/org.kde.plasma.desktop/contents/updates/org.glacier.launcher-icon.js"
    install -Dm644 ${./glacier-icon.svg} "$out/share/icons/hicolor/scalable/apps/glacier-launcher.svg"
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
  programs.kde-pim.enable = false;
  environment.plasma6.excludePackages = with pkgs.kdePackages; [
    elisa
    kate
    khelpcenter
    plasma-workspace-wallpapers
  ];
  environment.systemPackages = [ glacierAppearance ] ++ (with pkgs; [
    bazaar
    firefox
    kdePackages.dolphin
    kdePackages.konsole
    kdePackages.systemsettings
  ]) ++ lib.optional config.systemPreferences.resolved.lutris pkgs.lutris
     ++ lib.optional config.systemPreferences.resolved.vlc pkgs.vlc;
}
