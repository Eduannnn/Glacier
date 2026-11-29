{ lib, pkgs, ... }:
let
  fastfetch = pkgs.writeShellApplication {
    name = "fastfetch";
    text = ''
      if [[ -t 1 && "''${TERM:-dumb}" != dumb ]]; then
        exec ${lib.getExe pkgs.fastfetch} --logo-type file-raw --logo ${./glacier-fastfetch.ansi} "$@"
      fi
      exec ${lib.getExe pkgs.fastfetch} --logo-type none "$@"
    '';
  };
in {
  environment.systemPackages = [ fastfetch ];
}
