#!/usr/bin/env bash
# Extract Ubuntu packages into the ignored build tree without installing system packages.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
mkdir -p build/tools/debs build/tools/root build/tools/bin
packages=(verilator yosys nextpnr-ecp5 gcc-riscv64-unknown-elf graphviz)
mapfile -t missing < <(apt-get -s install --no-install-recommends "${packages[@]}" |
    awk '/^Inst / {print $2}')
(
    cd build/tools/debs
    if (( ${#missing[@]} )); then
        apt-get -o Acquire::Queue-Mode=access download "${missing[@]}"
    fi
    shopt -s nullglob
    for package in *.deb; do
        dpkg-deb -x "$package" ../root
    done
)

# Ubuntu's ECP5 binary can embed an absolute database directory. Preserve the
# installed package and, for that build only, relocate the unpacked copy.
router=build/tools/root/usr/bin/nextpnr-ecp5
if [[ -x "$router" && -d build/tools/root/usr/share/nextpnr/ecp5 ]]; then
    ln -sfn root/usr/share/nextpnr build/tools/chipdb
    python3 - "$router" <<'PY'
from pathlib import Path
import sys

original = Path(sys.argv[1])
data = original.read_bytes()
old, new = b"/usr/share/nextpnr/\0", b"build/tools/chipdb/\0"
if data.count(old) == 1:
    assert len(old) == len(new)
    relocated = Path("build/tools/bin/nextpnr-ecp5")
    relocated.write_bytes(data.replace(old, new))
    relocated.chmod(0o755)
PY
fi

cat > build/tools/env.sh <<'ENV'
apexrv_tools="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
apexrv_root="$apexrv_tools/root"
apexrv_multiarch="$(gcc -print-multiarch)"
export PATH="$apexrv_tools/bin:$apexrv_root/usr/bin:$PATH"
export LD_LIBRARY_PATH="$apexrv_root/usr/lib/$apexrv_multiarch:$apexrv_root/lib/$apexrv_multiarch${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
if [[ -d "$apexrv_root/usr/share/verilator" ]]; then
    export VERILATOR_ROOT="$apexrv_root/usr/share/verilator"
fi
if [[ -d "$apexrv_root/usr/lib/$apexrv_multiarch/graphviz" ]]; then
    export GVBINDIR="$apexrv_root/usr/lib/$apexrv_multiarch/graphviz"
fi
ENV
source build/tools/env.sh
if [[ -n "${GVBINDIR:-}" ]]; then
    dot -c
fi
verilator --version
yosys -V
nextpnr-ecp5 --version
nextpnr-ecp5 --help 2>&1 | awk '/--25k/ {found=1} END {exit !found}'
printf '%s\n' 'From the repository root, run: source build/tools/env.sh'
