typedef unsigned int u32;

u32 workload(void) {
    u32 state = 0x12345678u;
    u32 sum = 0;
    for (u32 i = 0; i < 192; ++i) {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        if ((i & 15) == 0)
            sum += i;
        if (state & 1)
            sum += state >> 8;
        else
            sum ^= state;
    }
    return sum;
}
