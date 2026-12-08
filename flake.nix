{
  description = "aleph-godel: SGM-certified Physical RSI flight safety & MEKF kernel for Elodin Aleph (STM32H747 + Orin NX)";

  nixConfig = {
    extra-substituters = ["https://s3-us-west-2.amazonaws.com/elodin-nix-cache"];
    extra-trusted-public-keys = [
      "elodin-cache-1:vvbmIQvTOjcBjIs8Ri7xlT2I3XAmeJyF5mNlWB+fIwM="
    ];
    fallback = true;
  };

  inputs = {
    aleph.url = "github:elodin-sys/elodin/main?dir=aleph";
    nixpkgs.follows = "aleph/nixpkgs";
  };

  outputs = {
    self,
    nixpkgs,
    aleph,
    ...
  }: let
    system = "aarch64-linux";
    pkgs = import nixpkgs {inherit system;};
  in {
    packages.${system}.aleph-godel-ffi = pkgs.rustPlatform.buildRustPackage {
      pname = "aleph-godel-ffi";
      version = "0.1.0";
      src = ./.;
      cargoLock.lockFile = ./Cargo.lock;
      cargoBuildFlags = ["-p" "aleph-ffi" "--release"];
    };

    nixosModules.default = {config, ...}: {
      imports = with aleph.nixosModules; [
        "${nixpkgs}/nixos/modules/profiles/minimal.nix"
        jetpack
        hardware
        fs
        usb-eth
        wifi
        minimal
        elodin
        elodin-db
        aleph-serial-bridge
        tegrastats-bridge
        aleph-setup
        aleph-base
        stm
        mekf
        ./aleph/modules/godel-guard.nix
      ];

      nixpkgs.overlays = [
        aleph.overlays.jetpack
        aleph.overlays.default
      ];

      system.stateVersion = "25.11";
      services.aleph-godel-guard = {
        enable = true;
        package = self.packages.${system}.aleph-godel-ffi;
      };
    };

    nixosConfigurations.aleph-godel = nixpkgs.lib.nixosSystem {
      inherit system;
      modules = [self.nixosModules.default];
    };
  };
}
