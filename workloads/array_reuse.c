typedef unsigned int u32;

static volatile u32 words[24];

u32 workload(void) {
    for (u32 i = 0; i < 24; ++i)
        words[i] = i * 17 + 3;
    u32 total = 0;
    for (u32 pass = 0; pass < 16; ++pass)
        for (u32 i = 0; i < 24; ++i) {
            u32 value = words[i];
            total += value;
            words[i] = value + pass + 1;
        }
    return total;
}
