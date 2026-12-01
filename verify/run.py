"""Compare committed instructions, terminal faults, and external stores."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from verify.model import reference
from verify.programs import DATA_BASE, directed, randomized

COUNTERS = ("cycles", "retired", "stall_cycles", "load_stalls", "memory_stalls", "fetch_stalls",
            "branches", "branch_misses", "redirects")
MEMORIES = ((0, 0, 0), (0, 3, 0), (2, 4, 3))


def compare(expected, actual, context):
    if expected == actual:
        return
    for index, pair in enumerate(zip(expected, actual)):
        if pair[0] != pair[1]:
            raise AssertionError(f"{context}, event {index}: expected {pair[0]}, got {pair[1]}")
    raise AssertionError(f"{context}: expected {len(expected)} events, got {len(actual)}")


def run(sim, path, waits, seed=1, wave=None, baseline=False):
    payload = path.read_bytes()
    model, expected = reference(payload)
    expected_stores = [("S", *event[-3:]) for event in expected if event[0] == "R" and event[-2]]
    command = [str(sim.resolve()), str(path), *map(str, waits), str(seed), "1000000"]
    if wave is not None:
        command.append(str(wave))
    process = subprocess.run(command, text=True, capture_output=True, timeout=45)
    description = f"{path.name} waits={waits} memory_seed={seed}"
    if process.returncode:
        raise RuntimeError(f"{description}: {process.stderr.strip()}\n{process.stdout[-1000:]}")
    events, stores, counters = [], [], {}
    for line in process.stdout.splitlines():
        kind, *values = line.split()
        event = (kind, *map(int, values))
        if kind == "S":
            stores.append(event)
        elif kind in ("R", "T"):
            events.append(event)
        elif kind == "C" and not counters:
            counters = dict(zip(COUNTERS, event[1:], strict=True))
        else:
            raise AssertionError(f"{description}: unexpected simulator output {line!r}")
    compare(expected, events, description)
    compare(expected_stores, stores, f"{description} external stores")
    assert counters, f"{description}: counters missing"
    assert counters["retired"] == len(expected) - 1
    assert counters["stall_cycles"] == sum(counters[k] for k in COUNTERS[3:6])
    assert counters["branches"] == model.branches
    assert counters["branch_misses"] <= model.branches
    if baseline:
        assert counters["branch_misses"] == model.taken_branches
    return model, {
        "image_sha256": sha256(payload).hexdigest(),
        **counters,
        "cpi": counters["cycles"] / counters["retired"] if counters["retired"] else None,
        "branch_accuracy": (1 - counters["branch_misses"] / counters["branches"]
                            if counters["branches"] else None),
        "stores": len(stores),
        "terminal_cause": expected[-1][-1],
    }


def sanity(name, model, row, memory, baseline):
    if name == "integer":
        assert model.registers[1] == 0x80000000 and model.registers[14] == 0xc0000000
        assert model.registers[23] == 0xffffffff and model.registers[0] == 0
    if name == "control":
        assert model.registers[25:27] == [6, 7] and row["stores"] == 0
    if name == "hazard":
        assert model.registers[8] == 3 and model.registers[11] == 65
        assert model.data[DATA_BASE + 12:DATA_BASE + 16] == bytes(4)
        if memory == (0, 0, 0) and baseline:
            assert row["load_stalls"] == 4
    if name == "precise_trap":
        assert model.data[DATA_BASE:DATA_BASE + 8] == b"\x07" + bytes(7)
    if name in {"branch_mix", "array_reuse", "pointer_chase"}:
        assert row["terminal_cause"] == 3
        assert int.from_bytes(model.data[0x7000:0x7004], "little") == workload_signature(name)


def workload_signature(name):
    if name == "array_reuse":
        return sum(i * 17 + 3 + p * (p + 1) // 2 for p in range(16) for i in range(24))
    if name == "pointer_chase":
        links = [11, 6, 9, 13, 0, 14, 12, 2, 15, 8, 1, 3, 5, 7, 4, 10]
        index = signature = 0
        for _ in range(128):
            index = links[index]
            signature = ((signature << 3) & 0xffffffff) ^ (signature >> 29) ^ index
        return signature
    state, result = 0x12345678, 0
    for i in range(192):
        state ^= (state << 13) & 0xffffffff
        state ^= state >> 17
        state ^= (state << 5) & 0xffffffff
        if i % 16 == 0:
            result += i
        result = (result + (state >> 8)) if state % 2 else result ^ state
        result &= 0xffffffff
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", type=Path, required=True)
    parser.add_argument("--bin-dir", type=Path, default=Path("build/workloads"))
    parser.add_argument("--seeds", type=int, default=24)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--wave", type=Path)
    args = parser.parse_args()
    generated = Path("build/tests")
    generated.mkdir(parents=True, exist_ok=True)
    cases = {}
    for name, program in {**directed(), **{f"random_{i:02}": randomized(i) for i in range(args.seeds)}}.items():
        cases[name] = generated / f"{name}.bin"
        cases[name].write_bytes(program)

    for name in ("branch_mix", "array_reuse", "pointer_chase"):
        cases[name] = args.bin_dir / f"{name}.bin"

    runs, instructions = 0, 0
    for name, program in cases.items():
        for waits in MEMORIES:
            wave = args.wave if name == "hazard" and waits == (0, 3, 0) else None
            if wave is not None:
                wave.parent.mkdir(parents=True, exist_ok=True)
            model, row = run(args.sim, program, waits, seed=runs + 1, wave=wave, baseline=args.baseline)
            sanity(name, model, row, waits, args.baseline)
            runs += 1
            instructions += row["retired"]
    summary = {"status": "pass", "programs": len(cases), "runs": runs,
               "random_seeds": args.seeds, "retirement_comparisons": instructions,
               "memory_profiles": MEMORIES}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"PASS {runs} runs, {len(cases)} programs and {instructions} retired instructions")


if __name__ == "__main__":
    main()
