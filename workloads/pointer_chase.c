typedef unsigned int u32;

static const volatile u32 links[16] = {
    11, 6, 9, 13, 0, 14, 12, 2, 15, 8, 1, 3, 5, 7, 4, 10,
};

u32 workload(void) {
    u32 index = 0;
    u32 signature = 0;
    for (u32 i = 0; i < 128; ++i) {
        index = links[index];
        signature = ((signature << 3) | (signature >> 29)) + index;
    }
    return signature;
}
