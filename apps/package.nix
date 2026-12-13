{ pkgs, name, entry, files ? [], gui ? false, tools ? [], qtInputs ? [] }:
let
  pristine = import pkgs.path { inherit (pkgs.stdenv.hostPlatform) system; };
  python = if gui then pristine.python3.withPackages (p: [ p.pyqt6 ]) else pkgs.python3;
in pkgs.stdenvNoCC.mkDerivation {
  inherit name;
  meta.mainProgram = name;
  dontUnpack = true;
  nativeBuildInputs = [ pkgs.makeWrapper ] ++ pkgs.lib.optional gui pkgs.qt6.wrapQtAppsHook;
  buildInputs = pkgs.lib.optional gui pkgs.qt6.qtbase ++ qtInputs;
  dontWrapQtApps = true;
  installPhase = ''
    runHook preInstall
    mkdir -p "$out/libexec" "$out/bin"
    cp ${entry} "$out/libexec/main.py"
    cp ${../schema/preferences.py} "$out/libexec/preferences.py"
    cp ${../schema/settings.schema.json} "$out/libexec/settings.schema.json"
    ${pkgs.lib.concatMapStringsSep "\n" (file: ''cp ${file} "$out/libexec/${builtins.baseNameOf file}"'') files}
    ${pkgs.lib.optionalString gui ''
      cp ${./appearance.py} "$out/libexec/appearance.py"
      cp ${../modules/glacier-icon.svg} "$out/libexec/glacier-icon.svg"
    ''}
    makeWrapper ${python}/bin/python3 "$out/bin/$name" \
      --add-flags "$out/libexec/main.py" \
      --set PYTHONTZPATH ${pkgs.tzdata}/share/zoneinfo \
      --set PYTHONNOUSERSITE 1 \
      ${pkgs.lib.optionalString (tools != []) "--prefix PATH : ${pkgs.lib.escapeShellArg (pkgs.lib.makeBinPath tools)}"} \
      ${pkgs.lib.optionalString gui ''"''${qtWrapperArgs[@]}"''}
    runHook postInstall
  '';
}
