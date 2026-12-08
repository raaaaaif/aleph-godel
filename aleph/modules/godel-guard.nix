{
  config,
  lib,
  pkgs,
  ...
}: let
  cfg = config.services.aleph-godel-guard;
in {
  options.services.aleph-godel-guard = {
    enable = lib.mkEnableOption "aleph-godel SGM-certified flight safety and MEKF pre-integration daemon";
    package = lib.mkOption {
      type = lib.types.package;
      description = "Compiled aarch64-linux aleph-godel package.";
    };
    elodinDbAddr = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1:2240";
    };
  };

  config = lib.mkIf cfg.enable {
    systemd.services.aleph-godel-guard = {
      description = "aleph-godel SCHED_FIFO 80 flight safety guard";
      after = ["elodin-db.service" "aleph-serial-bridge.service"];
      wants = ["elodin-db.service"];
      wantedBy = ["multi-user.target"];
      serviceConfig = {
        ExecStart = "${cfg.package}/bin/wcet_bench";
        Restart = "on-failure";
        CPUSchedulingPolicy = "fifo";
        CPUSchedulingPriority = 80;
        MemoryLock = "infinity";
      };
    };
  };
}
