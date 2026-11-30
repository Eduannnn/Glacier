{ config, ... }:
let
  release = builtins.fromJSON (builtins.readFile ../schema/release.json);
  nixos = config.system.nixos.release;
in {
  system.nixos.distroName = release.name;
  system.nixos.distroId = "glacier";
  system.nixos.extraOSReleaseArgs = {
    VERSION_ID = release.version;
    VERSION = release.version;
    PRETTY_NAME = "${release.name} ${release.version}";
    ID_LIKE = "nixos";
    NIXOS_VERSION_ID = nixos;
    HOME_URL = "https://glacieros.org/";
  };
  system.systemBuilderCommands = ''
    ln -s ${../schema/release.json} "$out/glacier-release.json"
  '';
}
