"""Render measured hazard and redirect waveforms from the baseline Verilator VCD."""

import argparse
from bisect import bisect_right
import gzip
from hashlib import sha256
from html import escape
import json
from pathlib import Path


class Trace:
    def __init__(self, file):
        self.signals = {}
        self.changes = {}
        scopes = []
        timestamp = 0
        for line in file.read_text().splitlines():
            fields = line.split()
            if not fields:
                continue
            head = fields[0]
            if head == "$scope":
                scopes.append(fields[2])
            elif head == "$upscope":
                scopes.pop()
            elif head == "$var" and scopes == ["TOP", "apex_core"]:
                width, code, name = int(fields[2]), fields[3], fields[4]
                self.signals[name] = (width, code)
                self.changes[code] = []
            elif head.startswith("#"):
                timestamp = int(head[1:])
            elif head[0] in "01b":
                code = fields[1] if head[0] == "b" else head[1:]
                bits = head[1:] if head[0] == "b" else head[0]
                if code in self.changes:
                    self.changes[code].append((timestamp, int(bits, 2)))

    def history(self, name, top_bit=False):
        width, code = self.signals[name]
        history = self.changes[code]
        if not top_bit:
            return history
        result = []
        for time, value in history:
            valid = value >> (width - 1)
            if not result or valid != result[-1][1]:
                result.append((time, valid))
        return result

    def value(self, name, time, top_bit=False):
        history = self.history(name, top_bit)
        index = bisect_right(history, time, key=lambda change: change[0])
        return history[index - 1][1] if index else 0


def cycle(edge):
    return (edge - 5) // 10


def label(x, y, content, size, fill="#18304a", family="DejaVu Sans, sans-serif"):
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
            f'fill="{fill}">{escape(content)}</text>')


def render(trace, output, name, description, tracks, left, right, markers):
    width = 1100
    origin = 205
    top = 131
    row_h = 36
    height = top + row_h * len(tracks) + 34
    scale = (width - origin - 32) / (right - left)

    def x(time):
        return round(origin + (time - left) * scale, 2)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">',
        f'<title>{escape(name)}</title>',
        f'<desc>{escape(description)}</desc>',
        f'<rect width="{width}" height="{height}" fill="#fbfdff"/>',
        label(30, 37, name, 24),
        label(30, 63, description, 13, "#365672"),
    ]
    for edge, marker in markers:
        gx = x(edge)
        svg.append(f'<line x1="{gx}" y1="104" x2="{gx}" y2="{height-27}" '
                   'stroke="#bc7a4d" stroke-width="2" stroke-dasharray="5 4"/>')
        svg.append(label(gx + 4, 95, marker, 13, "#83502e"))
    for edge in range(left, right + 1, 10):
        gx = x(edge)
        svg.append(f'<line x1="{gx}" y1="122" x2="{gx}" y2="{height-23}" '
                   'stroke="#d5e0ec" stroke-width="1"/>')
        if edge != right:
            svg.append(label(gx + 4, 119, f"cycle {cycle(edge)}", 10, "#546b82"))

    for row, (signal, title, style) in enumerate(tracks):
        baseline = top + row * row_h
        svg.append(label(30, baseline + 18, title, 13))
        series = [(left, trace.value(signal, left, style == "valid"))]
        for time, value in trace.history(signal, style == "valid"):
            if left < time < right and value != series[-1][1]:
                series.append((time, value))
        series.append((right, series[-1][1]))
        if style == "hex":
            for (first, value), (last, _) in zip(series, series[1:]):
                start, end = x(first), x(last)
                svg.append(f'<rect x="{start}" y="{baseline + 4}" width="{end - start:.2f}" '
                           'height="20" fill="#eaf1f9" stroke="#89a5bf"/>')
                if end - start > 40:
                    svg.append(label(start + 6, baseline + 18, f"0x{value:02x}", 11, "#1c496e",
                                     "DejaVu Sans Mono, monospace"))
        else:
            old_y = baseline + 21 - 15 * series[0][1]
            path = f"M {x(left)},{old_y}"
            for time, value in series[1:]:
                new_y = baseline + 21 - 15 * value
                path += f" H {x(time)} V {new_y}"
            color = "#865332" if signal in {"load_use", "wait_data", "redirect", "d_ready"} else "#276780"
            svg.append(f'<path d="{path}" stroke="{color}" stroke-width="2" fill="none"/>')
    svg.append("</svg>")
    output.write_text("\n".join(svg) + "\n")


def capture(source, out):
    out.mkdir(parents=True, exist_ok=True)
    trace = Trace(source)
    rising = [time for time, value in trace.history("clk") if value and time >= 15]

    def at(signal, edge):
        return trace.value(signal, edge - 1)

    interlock = next(t for t in rising if at("load_use", t) and not at("wait_data", t))
    load_ack = next(t for t in rising if t > interlock and at("mem_load", t) and at("d_ready", t))
    assert trace.value("ex", interlock, True) == 0
    assert trace.value("id", interlock, True) == 1

    recovery = next(t for t in rising if at("redirect", t) and not at("wait_data", t))
    target = at("exec_next_pc", recovery)
    assert trace.value("pc", recovery) == target
    assert trace.value("id", recovery, True) == trace.value("ex", recovery, True) == 0

    render(trace, out / "load-use.svg", "Load-use under backpressure",
           "A inserts the interlock bubble. B captures the acknowledged load for WB forwarding.",
           [("clk", "clock", "bit"), ("load_use", "load-use request", "bit"),
            ("wait_data", "MEM holds pipeline", "bit"), ("d_ready", "data ready", "bit"),
            ("id", "ID valid", "valid"), ("ex", "EX valid", "valid"),
            ("mem_load", "MEM is a load", "bit"), ("retire_valid", "retire valid", "bit"),
            ("retire_pc", "retire PC", "hex")],
           interlock - 20, load_ack + 40, [(interlock, "A"), (load_ack, "B")])
    render(trace, out / "redirect.svg", "Taken branch recovery",
           f"C redirects fetch to 0x{target:02x} and clears the younger ID and EX entries.",
           [("clk", "clock", "bit"), ("redirect", "EX redirect", "bit"),
            ("id", "ID valid", "valid"), ("ex", "EX valid", "valid"),
            ("fetch_fire", "IF accepts word", "bit"), ("pc", "fetch PC", "hex"),
            ("retire_valid", "retire valid", "bit"), ("retire_pc", "retire PC", "hex")],
           recovery - 30, recovery + 60, [(recovery, "C")])
    raw = source.read_bytes()
    (out / "hazard.vcd.gz").write_bytes(gzip.compress(raw, mtime=0))
    data = {"configuration": "baseline", "case": "hazard", "wait_profile": [0, 3, 0],
            "vcd_sha256": sha256(raw).hexdigest(), "interlock_cycle": cycle(interlock),
            "load_ack_cycle": cycle(load_ack), "redirect_cycle": cycle(recovery),
            "redirect_target_hex": f"0x{target:08x}"}
    (out / "events.json").write_text(json.dumps(data, indent=2) + "\n")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vcd", type=Path, default=Path("build/waves/baseline.vcd"))
    parser.add_argument("--output", type=Path, default=Path("build/portfolio-export/waves"))
    args = parser.parse_args()
    print(json.dumps(capture(args.vcd, args.output), indent=2))


if __name__ == "__main__":
    main()
