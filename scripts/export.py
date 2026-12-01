"""Package measured Five-Stage Pipelined RISC-V Processor evidence and name every input with its SHA-256 hash."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from scripts.benchmark import PROFILES, WORKLOADS
from scripts.wave import capture
from verify.run import CONFIGS


def read(path):
    return json.loads(path.read_text())


def write(path, contents):
    path.write_text(json.dumps(contents, indent=2) + "\n")


def source_hashes():
    paths = [Path("Makefile")]
    for folder, pattern in (("rtl", "*.sv"), ("sim", "*.cpp"), ("verify", "*.py"),
                            ("scripts", "*.py"), ("scripts", "*.json"), ("scripts", "*.sh"), ("workloads", "*")):
        paths.extend(path for path in Path(folder).glob(pattern) if path.is_file())
    return {str(path): sha256(path.read_bytes()).hexdigest() for path in sorted(paths)}


def export(build, out):
    benchmarks = read(build / "benchmarks.json")
    fpga = read(build / "fpga.json")
    verification = [read(build / f"{name}-tests.json") for name in CONFIGS]
    assert benchmarks["configuration_parameters"] == CONFIGS
    assert [(row["configuration"], row["parameters"]) for row in fpga["rows"]] == list(CONFIGS.items())
    assert [(row["configuration"], row["status"]) for row in verification] == [
        (name, "pass") for name in CONFIGS]
    measured = {(row["configuration"], row["workload"], row["memory_profile"])
                for row in benchmarks["rows"]}
    assert len(measured) == len(benchmarks["rows"])
    assert measured == {(config, workload, profile) for config in CONFIGS
                        for workload in WORKLOADS for profile in PROFILES}
    out.mkdir(parents=True, exist_ok=True)
    write(out / "benchmarks.json", benchmarks)
    write(out / "fpga.json", fpga)
    write(out / "verification.json", {"schema_version": 1, "configurations": verification})
    wave = capture(build / "waves/baseline.vcd", out / "waves")
    index = {
        "schema_version": 1,
        "project": "Five-Stage Pipelined RISC-V Processor",
        "isa": "RV32I",
        "pipeline": ["IF", "ID", "EX", "MEM", "WB"],
        "artifacts": {"verification": "verification.json", "benchmarks": "benchmarks.json",
                      "fpga": "fpga.json", "wave_events": "waves/events.json",
                      "raw_vcd_gzip": "waves/hazard.vcd.gz"},
        "verification_runs": sum(row["runs"] for row in verification),
        "retirement_comparisons": sum(row["retirement_comparisons"] for row in verification),
        "benchmark_rows": len(benchmarks["rows"]),
        "routed_configurations": sum(row["routing"]["status"] == "pass" for row in fpga["rows"]),
        "wave_vcd_sha256": wave["vcd_sha256"],
        "source_sha256": source_hashes(),
    }
    write(out / "portfolio.json", index)
    print(f"Wrote Five-Stage Pipelined RISC-V Processor evidence to {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path("build"))
    parser.add_argument("--output", type=Path, default=Path("build/portfolio-export"))
    args = parser.parse_args()
    export(args.build, args.output)


if __name__ == "__main__":
    main()
