"""Run identical, differentially checked workload binaries across configurations."""

import argparse
import json
from pathlib import Path
import subprocess

from verify.run import CONFIGS, run, sanity

WORKLOADS = ("branch_mix", "array_reuse", "pointer_chase")
PROFILES = {"same_cycle": (0, 0, 0), "wait_3_5": (3, 5, 0)}


def version(command):
    return subprocess.check_output([command, "--version"], text=True).splitlines()[0]


def rate(hits, misses):
    return hits / (hits + misses) if hits + misses else None


def benchmark(verilator, compiler):
    rows = []
    for profile, waits in PROFILES.items():
        for workload in WORKLOADS:
            control = None
            image = Path(f"build/workloads/{workload}.bin")
            for config in CONFIGS:
                simulator = Path(f"build/{config}/Vapex_core")
                model, row = run(simulator, image, waits, config=config)
                sanity(workload, model, row, waits, config)
                if control is None:
                    control = row
                assert row["retired"] == control["retired"]
                assert row["image_sha256"] == control["image_sha256"]
                row.update(configuration=config, workload=workload, memory_profile=profile,
                           i_hit_rate=rate(row["i_hits"], row["i_misses"]),
                           d_hit_rate=rate(row["d_hits"], row["d_misses"]),
                           cycle_speedup=control["cycles"] / row["cycles"],
                           signature_hex=f"{int.from_bytes(model.data[0x7000:0x7004], 'little'):08x}")
                rows.append(row)
    return {
        "schema_version": 1,
        "tools": {"verilator": version(verilator), "riscv_gcc": version(compiler)},
        "configuration_parameters": CONFIGS,
        "memory_profiles": {name: dict(zip(("i_wait", "d_wait", "jitter"), waits))
                            for name, waits in PROFILES.items()},
        "memory_seed": 1,
        "cycle_window": "first edge after reset through the edge reporting the terminal trap",
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verilator", default="verilator")
    parser.add_argument("--compiler", default="riscv64-unknown-elf-gcc")
    parser.add_argument("--output", type=Path, default=Path("build/benchmarks.json"))
    args = parser.parse_args()
    data = benchmark(args.verilator, args.compiler)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2) + "\n")
    for row in data["rows"]:
        if row["memory_profile"] == "wait_3_5":
            print(f'{row["workload"]:14} {row["configuration"]:8} {row["cycles"]:5} cycles '
                  f'CPI {row["cpi"]:5.2f}   {row["cycle_speedup"]:4.2f}x vs baseline')
    print(f"Wrote {len(data['rows'])} verified measurements to {args.output}")


if __name__ == "__main__":
    main()
