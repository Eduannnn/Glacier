{ modulesPath, pkgs, lib, source, nixpkgs, closures, ... }:
let
  release = builtins.fromJSON (builtins.readFile ../schema/release.json);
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
    tools = with pkgs; [ systemd ];
  };
  launch = pkgs.writeShellScriptBin "install-system" ''
    export NIXOS_INSTALLATION_BACKEND=${lib.getExe backend}
    exec ${lib.getExe gui} "$@"
  '';
  desktop = pkgs.makeDesktopItem {
    name = "install-system";
    desktopName = "Install NixOS";
    exec = lib.getExe launch;
    icon = "system-software-install";
    categories = [ "System" ];
  };
in {
  imports = [
    ../modules/release.nix
    (modulesPath + "/installer/cd-dvd/installation-cd-graphical-base.nix")
  ];

  image.baseName = lib.mkForce "glacier-${release.version}-x86_64-linux";
  isoImage = {
    edition = "gaming";
    makeBiosBootable = false;
    squashfsCompression = "zstd -Xcompression-level 3";
    storeContents = closures ++ [ pkgs.stdenv pkgs.stdenvNoCC ];
  };
  environment.etc."installation-source".source = source;
  environment.etc."installation-nixpkgs".source = nixpkgs.outPath;
  environment.systemPackages = [ desktop launch pkgs.nix pkgs.kdePackages.konsole ];
  environment.etc."xdg/autostart/install-system.desktop".source =
    "${desktop}/share/applications/install-system.desktop";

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
