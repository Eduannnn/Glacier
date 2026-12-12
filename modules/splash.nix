{ config, lib, pkgs, ... }:
let
  plymouth = config.boot.plymouth.package;
  status = name: "-${plymouth}/bin/plymouth update --status=glacier-${name}";
  mark = pkgs.runCommand "glacier-plymouth-logo.png" {
    nativeBuildInputs = [ pkgs.librsvg ];
  } ''
    sed 's/viewBox="0 0 165 140"/viewBox="0 5.6 165 119"/' ${./glacier-icon.svg} > mark.svg
    rsvg-convert --width 990 mark.svg -o "$out"
  '';
  theme = pkgs.runCommand "glacier-plymouth-theme" {
    nativeBuildInputs = [ pkgs.librsvg ];
  } ''
    dir="$out/share/plymouth/themes/glacier"
    mkdir -p "$dir"
    cp ${mark} "$dir/mark.png"
    cp ${./glacier-plymouth.script} "$dir/glacier.script"
    cat > "$dir/glacier.plymouth" <<THEME
    [Plymouth Theme]
    Name=Glacier
    ModuleName=script

    [script]
    ImageDir=$dir
    ScriptFile=$dir/glacier.script
    THEME
    bar_asset() {
      printf '<svg xmlns="http://www.w3.org/2000/svg" width="%s" height="12"><rect width="100%%" height="100%%" rx="%s" fill="%s"/></svg>' \
        "$2" "$3" "$4" | rsvg-convert -o "$dir/$1.png"
    }
    bar_asset cap 12 6 '#f3f5f6'
    bar_asset line 12 0 '#f3f5f6'
    bar_asset track 820 6 '#36383a'
  '';
in {
  boot.plymouth = {
    enable = true;
    theme = "glacier";
    themePackages = [ theme ];
    logo = mark;
  };

  # Report discrete events to the existing daemon. No extra boot targets or
  # dependencies on networking, a display manager or a specific session.
  boot.initrd.systemd.services = {
    plymouth-start.serviceConfig.ExecStartPost = lib.mkAfter [ (status "mount") ];
    initrd-switch-root.serviceConfig.ExecStartPre = [ (status "switch") ];
  };
  systemd.services = {
    systemd-remount-fs.serviceConfig.ExecStartPre = [ (status "services") ];
    plymouth-reboot.serviceConfig.ExecStartPost = lib.mkAfter [ (status "stopping") ];
    plymouth-poweroff.serviceConfig.ExecStartPost = lib.mkAfter [ (status "stopping") ];
  };
}
