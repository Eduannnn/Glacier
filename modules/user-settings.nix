{ config, lib, pkgs, ... }:
let
  schema = builtins.fromJSON (builtins.readFile ../schema/settings.schema.json);
  snapshotPath = ../candidate-settings.json;
  raw = if builtins.pathExists snapshotPath
    then builtins.fromJSON (builtins.readFile snapshotPath)
    else { schemaVersion = 1; };
  valid = key: value:
    let field = schema.properties.${key}; in
    if field ? const then value == field.const
    else if field ? enum then builtins.elem value field.enum
    else if field.type == "integer" then builtins.isInt value && value >= field.minimum && value <= field.maximum
    else if field.type == "boolean" then builtins.isBool value
    else builtins.isString value && builtins.match field.pattern value != null;
  cfg = config.systemPreferences;
  install = cfg.installation;
  defaults = {
    inherit (install) hostname timezone locale keyboard autoLogin;
    bluetooth = true;
    sunshine = false;
    decky = false;
    ssh = false;
    lutris = false;
    vlc = false;
    swapGiB = schema.properties.swapGiB.default;
    automaticUpdates = false;
    selinuxMode = schema.properties.selinuxMode.default;
    upstreamNixUpdates = schema.properties.upstreamNixUpdates.default;
    defaultSession = "gaming";
    graphicsDriver = "auto";
    adaptiveSync = false;
    performanceEpp = false;
  };
  val = field: raw.${field} or defaults.${field};
  snapshot = pkgs.writeText "settings.json" (builtins.toJSON raw);
in {
  options.systemPreferences = {
    requested = lib.mkOption { type = lib.types.attrs; readOnly = true; };
    resolved = lib.mkOption { type = lib.types.attrs; readOnly = true; };
    detectedGraphics = lib.mkOption {
      type = lib.types.enum [ "mesa" "nvidia-open" "nvidia-proprietary" ];
      default = "mesa";
    };
  };

  config = {
    assertions = [
      {
        assertion = builtins.isAttrs raw && (raw.schemaVersion or null) == 1
          && lib.all (key: schema.properties ? ${key} && valid key raw.${key}) (builtins.attrNames raw);
        message = "The system settings snapshot failed schema validation.";
      }
      {
        assertion = val "timezone" != "" && !(lib.hasPrefix "/" (val "timezone"))
          && !(lib.hasSuffix "/" (val "timezone"));
        message = "A relative IANA timezone is required.";
      }
    ];

    systemPreferences.requested = raw;
    systemPreferences.resolved = lib.mapAttrs (key: _: val key) defaults;
    system.systemBuilderCommands = ''
      ln -s ${snapshot} "$out/user-settings.json"
      ln -s ${../flake.lock} "$out/release-lock.json"
      ln -s ${pkgs.writeText "effective-preferences.json" (builtins.toJSON { ssh = config.services.openssh.enable; })} "$out/effective-preferences.json"
    '' + lib.optionalString (builtins.pathExists ../glacier-source.json) ''
      ln -s ${../glacier-source.json} "$out/glacier-source.json"
    '';

    networking.hostName = lib.mkDefault (val "hostname");
    time.timeZone = lib.mkDefault (val "timezone");
    i18n.defaultLocale = lib.mkDefault (val "locale");
    console.useXkbConfig = true;
    services.xserver.xkb.layout = lib.mkDefault (val "keyboard");
    swapDevices = lib.optional (val "swapGiB" > 0) {
      device = "/var/lib/glacier-swapfile";
      size = val "swapGiB" * 1024;
      options = [ "nofail" ];
    };
    hardware.bluetooth.enable = lib.mkDefault (val "bluetooth");
    hardware.bluetooth.powerOnBoot = lib.mkDefault true;
  };
}
