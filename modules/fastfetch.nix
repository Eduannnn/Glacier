{ lib, pkgs, ... }:
let
  logo = pkgs.runCommand "glacier-fastfetch-logo.png" { } ''
    base64 --decode ${./glacier-fastfetch.png.b64} > "$out"
  '';
  fastfetch = pkgs.writeShellApplication {
    name = "fastfetch";
    text = ''
      if [[ -t 1 && "''${TERM:-dumb}" != dumb && "''${TERM:-}" != linux ]]; then
        exec ${lib.getExe pkgs.fastfetch} --logo-type iterm --logo ${logo} \
          --logo-width 28 --logo-height 12 "$@"
      fi
      exec ${lib.getExe pkgs.fastfetch} --logo-type none "$@"
    '';
  };
in {
  environment.systemPackages = [ fastfetch ];
}
