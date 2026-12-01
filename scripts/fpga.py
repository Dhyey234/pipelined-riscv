"""Map and route the processor core with the same ECP5 setup for each configuration."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from verify.run import CONFIGS

SOURCES = sorted(Path("rtl").glob("*.sv"))
DEVICE = "LFE5U-25F"
PACKAGE = "CABGA381"
SPEED = "6"
TARGET_MHZ = 40
SEED = 1
WORK = Path("build/fpga")


def execute(command, log, timeout):
    with log.open("w") as capture:
        try:
            process = subprocess.run(command, stdout=capture, stderr=subprocess.STDOUT,
                                     timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"status": "timeout", "limit_seconds": timeout}
        except FileNotFoundError as error:
            return {"status": "missing_tool", "tool": error.filename}
    if process.returncode:
        return {"status": "failed", "returncode": process.returncode,
                "log_tail": log.read_text(errors="replace").splitlines()[-8:]}
    return {"status": "pass"}


def identify(tool, flag):
    try:
        return subprocess.check_output([tool, flag], text=True, stderr=subprocess.STDOUT).splitlines()[0]
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None


def map_and_route(name, yosys, nextpnr):
    params = CONFIGS[name]
    out = WORK / name
    out.mkdir(parents=True, exist_ok=True)
    netlist, report = out / "netlist.json", out / "route.json"
    netlist.unlink(missing_ok=True)
    report.unlink(missing_ok=True)

    yosys_script = out / "map.ys"
    overrides = " ".join(f"-set {key} {value}" for key, value in params.items())
    yosys_script.write_text(
        f"read_verilog -sv {' '.join(map(str, SOURCES))}\n"
        f"chparam {overrides} apex_core\n"
        "synth_ecp5 -top apex_core\n"
        "check -assert\n"
        f"write_json {netlist}\n"
    )
    mapping = execute([yosys, "-Q", "-T", "-s", str(yosys_script)], out / "yosys.log", 180)
    row = {"configuration": name, "parameters": params, "synthesis": mapping,
           "routing": {"status": "skipped"}, "fmax_mhz": None}
    if mapping["status"] != "pass":
        return row
    cells = json.loads(netlist.read_text())["modules"]["apex_core"]["cells"].values()
    area = dict(sorted(Counter(cell["type"] for cell in cells
                               if not cell["type"].startswith("$")).items()))
    mapping.update(cells=area, total_cells=sum(area.values()))

    command = [nextpnr, "--25k", "--package", PACKAGE, "--speed", SPEED, "--out-of-context",
               "--threads", "2", "--seed", str(SEED), "--freq", str(TARGET_MHZ),
               "--timing-allow-fail", "--json", str(netlist), "--report", str(report)]
    routing = execute(command, out / "nextpnr.log", 240)
    row["routing"] = routing
    if routing["status"] != "pass":
        return row
    results = json.loads(report.read_text())
    routing["utilization"] = results["utilization"]
    routing["clocks"] = results["fmax"]
    if len(results["fmax"]) == 1:
        row["fmax_mhz"] = next(iter(results["fmax"].values()))["achieved"]
        routing["meets_target"] = row["fmax_mhz"] >= TARGET_MHZ
    routing["clock_path_endpoints"] = [
        {"from": path["from"], "to": path["to"],
         "first_cell": path["path"][0]["from"]["cell"],
         "last_cell": path["path"][-1]["to"]["cell"]}
        for path in results.get("critical_paths", []) if path.get("path")
    ]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", action="append", choices=CONFIGS)
    parser.add_argument("--yosys", default="yosys")
    parser.add_argument("--nextpnr", default="nextpnr-ecp5")
    parser.add_argument("--output", type=Path, default=Path("build/fpga.json"))
    args = parser.parse_args()
    rows = []
    for name in args.config or CONFIGS:
        row = map_and_route(name, args.yosys, args.nextpnr)
        rows.append(row)
        print(f'{name}: synthesis {row["synthesis"]["status"]}, routing {row["routing"]["status"]}, '
              f'Fmax {row["fmax_mhz"]}', flush=True)
    result = {
        "schema_version": 1,
        "target": {"device": DEVICE, "package": PACKAGE, "speed_grade": int(SPEED),
                   "frequency_mhz": TARGET_MHZ, "seed": SEED, "out_of_context": True},
        "tools": {"yosys": identify(args.yosys, "-V"),
                  "nextpnr": identify(args.nextpnr, "--version")},
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    if any(row["routing"]["status"] != "pass" or row["fmax_mhz"] is None for row in rows):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
