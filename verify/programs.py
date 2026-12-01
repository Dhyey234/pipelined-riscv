"""Hand-encoded directed programs and deterministic randomized instruction streams."""

from random import Random
from struct import pack

EBREAK = 0x00100073
FENCE = 0x0ff0000f
NOP = 0x00000013
DATA_BASE = 0x4000


def u(op, rd, value):
    return (value & 0xfffff000) | (rd << 7) | op


def i(op, rd, f3, rs1, value):
    return ((value & 0xfff) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op


def r(rd, f3, rs1, rs2, f7=0):
    return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | 0x33


def s(f3, rs1, rs2, value):
    return (((value >> 5) & 127) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((value & 31) << 7) | 0x23


def b(f3, rs1, rs2, displacement):
    return (((displacement >> 12) & 1) << 31) | (((displacement >> 5) & 63) << 25) | (
        rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((displacement & 30) << 7) | (
        ((displacement >> 11) & 1) << 7) | 0x63


def j(rd, displacement):
    return (((displacement >> 20) & 1) << 31) | ((displacement & 0x7fe) << 20) | (
        ((displacement >> 11) & 1) << 20) | (displacement & 0xff000) | (rd << 7) | 0x6f


def addi(rd, rs1, value):
    return i(0x13, rd, 0, rs1, value)


def lw(rd, rs1, value=0):
    return i(0x03, rd, 2, rs1, value)


def image(words):
    return pack(f"<{len(words)}I", *words)


def directed():
    alu = [u(0x37, 1, 0x80000000), addi(2, 0, -1), addi(3, 0, 33), u(0x17, 4, 0xfffff000)]
    alu += [r(5 + f3, f3, 1, 3) for f3 in range(8)]
    alu += [r(13, 0, 1, 2, 32), r(14, 5, 1, 3, 32)]
    alu += [i(0x13, 15 + f3, f3, 1, 31 if f3 in (1, 5) else -3) for f3 in range(8)]
    alu += [i(0x13, 23, 5, 1, 0x41f), addi(0, 2, 1), addi(25, 0, 17), FENCE, 0x8330000f]
    memory = [u(0x37, 20, DATA_BASE), addi(1, 0, -128), s(2, 20, 1, 0)]
    for lane in range(4):
        memory += [i(0x03, 3 + lane, 0, 20, lane), i(0x03, 7 + lane, 4, 20, lane)]
        memory += [s(0, 20, 1, 4 + lane)]
    for lane in (0, 2):
        memory += [s(1, 20, 1, 8 + lane), i(0x03, 11 + lane, 1, 20, 8 + lane),
                   i(0x03, 12 + lane, 5, 20, 8 + lane)]
    memory += [lw(15, 20, 4), lw(0, 20), s(2, 20, 15, -4)]

    control = [u(0x37, 20, DATA_BASE), addi(1, 0, -1), addi(2, 0, 1)]
    for f3, a, c in ((0, 1, 1), (1, 1, 2), (4, 1, 2), (5, 2, 1), (6, 2, 1), (7, 1, 2)):
        control += [b(f3, a, c, 8), s(2, 20, 1, 0)]
    for f3, a, c in ((0, 1, 2), (1, 1, 1), (4, 2, 1), (5, 1, 2), (6, 1, 2), (7, 2, 1)):
        control += [b(f3, a, c, 8), addi(25, 25, 1)]
    control += [j(5, 8), s(2, 20, 1, 0), u(0x17, 6, 0), addi(6, 6, 17),
                i(0x67, 7, 0, 6, 0), s(2, 20, 1, 0), addi(26, 0, 7),
                b(0, 0, 0, 4), b(1, 0, 0, 2)]

    hazard = [u(0x37, 20, DATA_BASE), addi(1, 0, 41), s(2, 20, 1, 0),
              lw(2, 20), addi(3, 2, 1), s(2, 20, 3, 4),
              lw(4, 20, 4), s(2, 20, 4, 8), addi(5, 0, 3),
              addi(5, 5, -1), b(1, 5, 0, -4), addi(6, 5, 9),
              # A younger ALU result wins over another writer in WB.
              addi(7, 0, 1), addi(7, 7, 1), addi(8, 7, 1),
              # Hold EX while WB writes a dependency, then use it after WB drains.
              addi(9, 0, 61), lw(10, 20), addi(11, 9, 4),
              # A store, branch and JALR consume freshly loaded operands.
              lw(12, 20), b(1, 12, 0, 8), s(2, 20, 1, 12),
              u(0x17, 13, 0), addi(13, 13, 24), s(2, 20, 13, 16),
              lw(14, 20, 16), i(0x67, 15, 0, 14, 0), s(2, 20, 1, 12)]

    predictor_loop = [addi(1, 0, 8), addi(1, 1, -1), NOP, NOP, NOP, NOP, b(1, 1, 0, -20)]
    cache_policy = [u(0x37, 20, DATA_BASE), addi(1, 0, -128), s(2, 20, 1, 0),
                    lw(2, 20), i(0x03, 3, 4, 20, 0), s(0, 20, 0, 3), lw(4, 20),
                    s(2, 20, 1, 256), lw(5, 20), lw(6, 20, 256), lw(7, 20)]
    cases = {
        "predictor_loop": predictor_loop, "cache_policy": cache_policy,
        "misaligned_not_taken": [b(1, 0, 0, -2), addi(31, 0, 11)],
        "integer": alu, "lanes": memory, "control": control, "hazard": hazard,
        "jal_alignment": [j(1, 2)], "branch_alignment": [b(0, 0, 0, 2)],
        "jalr_alignment": [i(0x67, 1, 0, 0, 3)],
        "load_alignment": [i(0x03, 0, 1, 0, 1)],
        "store_alignment": [s(2, 0, 0, 2)], "ecall": [0x00000073],
        "illegal": [0xffffffff], "illegal_shift": [i(0x13, 2, 1, 1, 0x20)],
        "illegal_r": [r(1, 0, 1, 1, 1)], "illegal_branch": [b(2, 0, 0, 0)],
        "illegal_load": [i(0x03, 2, 3, 0, 0)], "illegal_store": [s(3, 0, 0, 0)],
        "illegal_jalr": [i(0x67, 1, 1, 0, 0)], "unsupported_fence_i": [0x100f],
        "precise_trap": [u(0x37, 20, DATA_BASE), addi(1, 0, 7), s(2, 20, 1, 0),
                         EBREAK, s(2, 20, 1, 4), addi(1, 0, 19)],
    }
    return {name: image([*words, EBREAK]) for name, words in cases.items()}


def randomized(seed, length=220):
    rng = Random(seed)
    words = [u(0x37, 20, DATA_BASE)]
    words += [addi(reg, 0, rng.randrange(-2048, 2048)) for reg in range(1, 17)]
    previous = 1
    for _ in range(length):
        kind = rng.randrange(10)
        a = previous if rng.randrange(3) else rng.randrange(17)
        c, rd, f3 = rng.randrange(17), rng.randrange(17), rng.randrange(8)
        address = rng.randrange(-63, 64)
        if kind < 3:
            f7 = 32 if f3 in (0, 5) and rng.randrange(2) else 0
            words.append(r(rd, f3, a, c, f7))
        elif kind < 5:
            imm = rng.randrange(-2048, 2048)
            if f3 in (1, 5):
                imm = rng.randrange(32) + (0x400 if f3 == 5 and rng.randrange(2) else 0)
            words.append(i(0x13, rd, f3, a, imm))
        elif kind < 7:
            f3 = rng.choice([0, 1, 2, 4, 5])
            size = 1 << (f3 % 4)
            words.extend([i(0x03, rd, f3, 20, address * size), addi(rd, rd, 1)])
        elif kind == 7:
            f3 = rng.randrange(3)
            words.append(s(f3, 20, a, address * (1 << f3)))
        elif kind == 8:
            profile = rng.choice([0, 1, 4, 5, 6, 7])
            words.extend([b(profile, a, c, 8), addi(rd, a, 11)])
        else:
            words.extend([j(rd, 8), s(2, 20, c, 256)])
        previous = rd
    return image([*words, EBREAK])
