{
  description = "Glacier installer and Steam Gaming Mode configuration";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      mkMachine = extra: nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [ ./configuration.nix ] ++ extra;
      };
      installed = mkMachine [ ];
      nvidia = mkMachine [{ systemPreferences.detectedGraphics = "nvidia-open"; }];
      legacy = mkMachine [{ systemPreferences.detectedGraphics = "nvidia-proprietary"; }];
      installer = nixpkgs.lib.nixosSystem {
        inherit system;
        specialArgs = {
          source = nixpkgs.lib.cleanSourceWith {
            src = self.outPath;
            filter = path: _: !(builtins.elem (baseNameOf path) [
              ".github" ".git" "docs" "tests" "__pycache__" "README.md"
            ]);
          };
          inherit nixpkgs;
          closures = map (x: x.config.system.build.toplevel) [ installed nvidia ]
            ++ installed.config.system.build.glacierHeliumSources;
        };
        modules = [ ./installer/iso.nix ];
      };
    in {
      nixosConfigurations = {
        inherit installed nvidia legacy installer;
      };
      packages.${system}.iso = installer.config.system.build.isoImage;
    };
}
