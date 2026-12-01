# Five-Stage Pipelined RISC-V Processor development

- Run commands from the repository root in Ubuntu WSL. Keep builds at two jobs or fewer. Work in this repository and keep Git history local.
- Establish architectural correctness before tuning. Run the baseline differential suite after changing shared RTL, then test every affected configuration.
- Keep the interpreter independent of RTL internals. Compare retirement in order and check external writes, including byte enables.
- Record the exact configuration, tools, and workload identity alongside measured results. Preserve failed or unmeasured statuses explicitly.
- Put generated scratch files under `build/`. Keep small, reproducible evidence and documentation in Git. Update `PROGRESS.md` when a milestone lands.
