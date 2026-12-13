{ modulesPath, pkgs, lib, source, nixpkgs, closures, ... }:
let
  ui = ./preview;
  backend = import ../apps/package.nix {
    inherit pkgs;
    name = "nixos-installation-backend";
    entry = ./install.py;
    tools = with pkgs; [
      coreutils util-linux gptfdisk parted dosfstools e2fsprogs openssl
      systemd nix nixos-install nixos-enter
    ];
  };
  gui = import ../apps/package.nix {
    inherit pkgs;
    name = "nixos-installation-gui";
    entry = ./wizard.py;
    gui = true;
    tools = with pkgs; [ systemd kdePackages.konsole gparted ];
    qtInputs = with pkgs.qt6; [ qtdeclarative qtsvg qtwayland ];
  };
  launch = pkgs.writeShellScriptBin "install-system" ''
    export GLACIER_UI=${ui}
    export QT_QUICK_CONTROLS_STYLE=Basic
    export QT_QUICK_BACKEND=software
    export NIXOS_INSTALLATION_BACKEND=${lib.getExe backend}
    exec ${lib.getExe gui} "$@"
  '';
  desktop = pkgs.makeDesktopItem {
    name = "install-system";
    desktopName = "Install Glacier";
    exec = lib.getExe launch;
    icon = "${ui}/assets/glacier-icon.png";
    categories = [ "System" ];
  };
in {
  imports = [
    ../modules/release.nix
    (modulesPath + "/installer/cd-dvd/installation-cd-graphical-base.nix")
  ];

  image.baseName = lib.mkForce "glacier-1.1.0-installer-test-x86_64-linux";
  isoImage = {
    edition = "gaming";
    makeBiosBootable = false;
    squashfsCompression = "zstd -Xcompression-level 3";
    storeContents = closures ++ [ pkgs.stdenv pkgs.stdenvNoCC ];
  };
  environment.etc."installation-source".source = source;
  environment.etc."installation-nixpkgs".source = nixpkgs.outPath;
  environment.systemPackages = [ desktop launch pkgs.nix pkgs.kdePackages.konsole ];
  security.polkit.enable = true;
  environment.etc."xdg/autostart/install-system.desktop".text = ''
    [Desktop Entry]
    Type=Application
    Name=Install Glacier
    Exec=${pkgs.writeShellScript "glacier-live-start" ''
      mkdir -p "$HOME/Desktop"
      install -m 755 ${desktop}/share/applications/install-system.desktop "$HOME/Desktop/Install Glacier.desktop"
      exec ${lib.getExe launch}
    ''}
  '';

  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  services.desktopManager.plasma6 = { enable = true; enableQt5Integration = false; };
  services.displayManager = {
    sddm = { enable = true; wayland.enable = true; };
    autoLogin = { enable = true; user = "nixos"; };
    defaultSession = "plasma";
  };
  environment.plasma6.excludePackages = [ pkgs.kdePackages.plasma-workspace-wallpapers ];
  programs.kde-pim.enable = false;
  boot.zfs.forceImportRoot = false;
  boot.kernelParams = [ "console=tty0" "console=ttyS0,115200n8" ];
}
