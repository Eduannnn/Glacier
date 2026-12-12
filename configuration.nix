{ config, lib, pkgs, ... }:
let
  settings = if builtins.pathExists ./candidate-settings.json
    then builtins.fromJSON (builtins.readFile ./candidate-settings.json)
    else { };
  selinuxEnabled = (settings.selinuxMode or "disabled") != "disabled";
in {
  imports = [
    ./hardware-configuration.nix
    ./modules/user-settings.nix
    ./modules/graphics.nix
    ./modules/release.nix
    ./modules/gaming.nix
    ./modules/performance-epp.nix
    ./modules/desktop.nix
    ({ lib, ... }: {
      # Keep Qt 6 and its plugins on the same cached nixpkgs package set.
      nixpkgs.overlays = lib.mkAfter [
        (final: prev:
          let pristine = import prev.path { inherit (prev.stdenv.hostPlatform) system; };
          in {
            inherit (pristine) qt6 qt6Packages;
          } // lib.optionalAttrs selinuxEnabled {
            # Rosetta can stall these checks or miscompile Qt's regex JIT.
            kdePackages = prev.kdePackages.overrideScope (_: kprev: {
              knotifications = kprev.knotifications.overrideAttrs (old: {
                env = (old.env or { }) // { QT_ENABLE_REGEXP_JIT = "0"; };
              });
            });
            gjs = prev.gjs.overrideAttrs (old: {
              checkPhase = lib.replaceStrings
                [ "meson test --print-errorlogs" ]
                [ "meson test --print-errorlogs --timeout-multiplier 4" ]
                old.checkPhase;
            });
          })
      ];
    })
    ./modules/fastfetch.nix
    ./modules/networking.nix
    ./modules/audio.nix
    ./modules/updates.nix
    ./modules/decky.nix
  ] ++ lib.optional selinuxEnabled ./modules/selinux.nix
    ++ lib.optional (builtins.pathExists ./site/default.nix) ./site/default.nix;

  system.stateVersion = "26.05";
  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  nixpkgs.config.allowUnfreePredicate = pkg:
    builtins.elem (lib.getName pkg) [
      "steam" "steam-unwrapped" "steam-original" "steam-runtime"
      "nvidia-x11" "nvidia-kernel-modules" "nvidia-settings" "nvidia-persistenced"
    ];
  boot.kernelPackages = lib.mkDefault pkgs.linuxPackages_latest;
  boot.kernelPatches = [{
    name = "dell-g5-5090-platform-profile";
    patch = ./modules/dell-g5-5090-platform-profile.patch;
  }];

  boot.loader.systemd-boot = {
    enable = true;
    # Leave room for a pending boot before the settings service prunes to ten.
    configurationLimit = 11;
  };
  boot.loader.timeout = 0;
  boot.plymouth = {
    enable = true;
    theme = "glacier";
    themePackages = [
      (pkgs.runCommand "glacier-plymouth-theme" { } ''
        theme="$out/share/plymouth/themes/glacier"
        mkdir -p "$theme"
        cp -L ${pkgs.plymouth}/share/plymouth/themes/spinner/*.png "$theme/"
        chmod -R u+w "$theme"
        cp ${config.boot.plymouth.logo} "$theme/watermark.png"
        sed -e "s|^ImageDir=.*|ImageDir=$theme|" \
            -e 's|^Name=Spinner$|Name=Glacier|' \
            -e 's|^WatermarkVerticalAlignment=.*|WatermarkVerticalAlignment=.43|' \
            ${pkgs.plymouth}/share/plymouth/themes/spinner/spinner.plymouth > "$theme/glacier.plymouth"
      '')
    ];
    logo = pkgs.runCommand "glacier-plymouth-logo.png" {
      nativeBuildInputs = [ pkgs.librsvg ];
    } ''
      rsvg-convert --keep-aspect-ratio --width 128 --height 128 ${./modules/glacier-icon.svg} -o "$out"
    '';
  };
  boot.kernelParams = [ "quiet" "plymouth.use-simpledrm" "systemd.show_status=auto" "rd.systemd.show_status=auto" ];
  boot.initrd.verbose = false;
  boot.loader.efi.canTouchEfiVariables = true;
  hardware.enableRedistributableFirmware = true;
  # The early loader applies only microcode matching the CPU vendor and signature.
  hardware.cpu.intel.updateMicrocode = lib.mkDefault true;
  security.polkit.enable = true;
}
