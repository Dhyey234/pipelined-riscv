"""Architectural RV32I interpreter. Its only inputs are the program and memory image."""

from operator import add, and_, eq, ge, lt, ne, or_, sub, xor
from struct import unpack_from

MASK = (1 << 32) - 1
MEMORY_SIZE = 65536


def sign(value, width):
    sign_bit = 1 << (width - 1)
    return (value & (sign_bit - 1)) - (value & sign_bit)


def signed_less(left, right):
    return int(sign(left, 32) < sign(right, 32))


def arshift(left, right):
    return sign(left, 32) >> (right % 32)


ALU = (add, lambda a, b: a << (b % 32), signed_less, lt, xor,
       lambda a, b: a >> (b % 32), or_, and_)
BRANCHES = {
    0: eq, 1: ne,
    4: lambda a, b: lt(sign(a, 32), sign(b, 32)),
    5: lambda a, b: ge(sign(a, 32), sign(b, 32)),
    6: lt, 7: ge,
}
LOADS = {0: (1, True), 1: (2, True), 2: (4, False), 4: (1, False), 5: (2, False)}
STORES = {0: 1, 1: 2, 2: 4}


class Fault(Exception):
    pass


class Machine:
    def __init__(self, image):
        if len(image) > MEMORY_SIZE:
            raise ValueError("image exceeds architectural test memory")
        self.code = image.ljust(MEMORY_SIZE, b"\0")
        self.data = bytearray(self.code)
        self.registers = [0] * 32
        self.pc = 0
        self.stopped = False
        self.branches = 0
        self.taken_branches = 0
        self.branch_history = []
        self.data_accesses = []

    def step(self):
        if self.stopped:
            raise RuntimeError("interpreter already stopped")
        pc = self.pc
        word = unpack_from("<I", self.code, pc)[0] if pc < len(self.code) else 0
        try:
            return self.execute(pc, word)
        except Fault as fault:
            self.stopped = True
            return "T", pc, word, fault.args[0]

    def execute(self, pc, word):
        opcode = word % 128
        rd = (word >> 7) % 32
        f3 = (word >> 12) % 8
        a = self.registers[(word >> 15) % 32]
        b = self.registers[(word >> 20) % 32]
        f7 = word >> 25
        immediate = sign(word >> 20, 12)
        successor = pc + 4
        write = None
        store = (0, 0, 0)
        branch_taken = None

        if opcode in (0x17, 0x37):
            write = (word & 0xfffff000) + (pc if opcode == 0x17 else 0)
        elif opcode == 0x33:
            if f7 == 0:
                write = ALU[f3](a, b)
            elif (f7, f3) in ((32, 0), (32, 5)):
                write = (sub if f3 == 0 else arshift)(a, b)
            else:
                raise Fault(2)
        elif opcode == 0x13:
            if f3 not in (1, 5):
                write = ALU[f3](a, immediate & MASK)
            elif f7 == 0:
                write = ALU[f3](a, immediate)
            elif f3 == 5 and f7 == 32:
                write = arshift(a, immediate)
            else:
                raise Fault(2)
        elif opcode == 0x6f:
            displacement = ((word >> 31) << 20) | (word & 0xff000)
            displacement |= ((word >> 20) & 1) << 11
            displacement |= (word >> 20) & 0x7fe
            write, successor = pc + 4, pc + sign(displacement, 21)
        elif opcode == 0x67 and f3 == 0:
            write, successor = pc + 4, (a + immediate) & ~1
        elif opcode == 0x63 and f3 in BRANCHES:
            branch_taken = BRANCHES[f3](a, b)
            if branch_taken:
                displacement = ((word >> 31) << 12) | ((word & 0x80) << 4)
                displacement |= ((word >> 20) & 0x7e0) | ((word >> 7) & 0x1e)
                successor = pc + sign(displacement, 13)
        elif opcode == 0x03 and f3 in LOADS:
            size, signed = LOADS[f3]
            address = (a + immediate) & MASK
            self.check_data_address(address, size, 4)
            self.data_accesses.append((False, address))
            write = int.from_bytes(self.data[address:address + size], "little", signed=signed)
        elif opcode == 0x23 and f3 in STORES:
            size = STORES[f3]
            displacement = sign((f7 << 5) | rd, 12)
            address = (a + displacement) & MASK
            self.check_data_address(address, size, 6)
            self.data_accesses.append((True, address))
            value = b & ((1 << (8 * size)) - 1)
            self.data[address:address + size] = value.to_bytes(size, "little")
            lane = address % 4
            store = (address - lane, ((1 << size) - 1) << lane, value << (8 * lane))
        elif opcode == 0x0f and f3 == 0:
            pass
        elif word in (0x00000073, 0x00100073):
            raise Fault(11 if word == 0x00000073 else 3)
        else:
            raise Fault(2)

        if successor % 4:
            raise Fault(0)
        if branch_taken is not None:
            self.branch_history.append((pc, word, branch_taken))
            self.branches += 1
            self.taken_branches += int(branch_taken)
        self.pc = successor & MASK
        if rd and write is not None:
            value = int(write) & MASK
            self.registers[rd] = value
            return "R", pc, word, self.pc, rd, value, *store
        return "R", pc, word, self.pc, 0, 0, *store

    def check_data_address(self, address, size, cause):
        if address % size:
            raise Fault(cause)
        if address + size > len(self.data):
            raise ValueError(f"test accessed unmodeled data address {address:#x}")


def reference(image, limit=200_000):
    machine = Machine(image)
    events = []
    for _ in range(limit):
        event = machine.step()
        events.append(event)
        if machine.stopped:
            return machine, events
    raise ValueError("instruction limit exceeded")
