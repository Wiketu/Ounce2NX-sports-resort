// Nintendo Switch Sports Resort: smaller dynamic AND static shadow maps.
// Source of patches/70-shadow.ini: run scripts/o2n_cave.py on this
// file after a change.
//
// 1. Dynamic shadow maps (1368 -> 688 / 344):
//    - main+0x196da4 (0x1e210801): fmul s1, s0, s1 (cascade shadow size)
//    - main+0x21b7d4 (0x1e220801): fmul s1, s0, s2 (light shadow size)
//    Scaling s0 by 0.5 (shadow:half) or 0.25 (shadow:small) shrinks the
//    dynamic shadow maps cleanly.
//
// 2. Static shadow maps (4096x4096 in Wuhu Hub/Bowling, 2048x2048 in
//    Ping Pong):
//    - main+0x6bdf00 (0xb9578909): ldr w9, [x8, #6024] right before
//      storing params[0] and calling StaticShadowInit (main+0x6bc890).
//    The game allocates four 4096x4096 static shadow / ESM textures
//    (static_shadow_depth 64 MiB + esm_blur_tmp 32 MiB + two 32 MiB
//    static shadow targets = 128-160 MiB of non-reclaimable GPU RAM!).
//    Halving (shadow:half -> 2048/1024) saves 96-120 MiB; quartering
//    (shadow:small -> 1024/512, min 256) saves 120-150 MiB and speeds
//    up the static shadow bake frame on scene transitions.
//    Register w10 is immediately overwritten at main+0x6bdf04.

//! base = 0x600
//! option = shadow:full off Shadow map: 1368 / 4K static (the game's)
//! option = shadow:half off Shadow map: 688 / 2K static
//! option = shadow:small on Shadow map: 344 / 1K static
//! note = shadow:half Coarser shadows, saves ~100 MiB RAM
//! note = shadow:small Coarsest shadows, saves ~140 MiB RAM
//! patch = @shadow:half main+0x196da4 0x1e210801 b:{half} Shadow map: half the game's size
//! patch = @shadow:half main+0x21b7d4 0x1e220801 b:{lhalf} Shadow map: half the game's size (lights)
//! patch = @shadow:half main+0x6bdf00 0xb9578909 b:{shalf} Static shadow map: half the game's size
//! patch = @shadow:small main+0x196da4 0x1e210801 b:{small} Shadow map: a quarter of the game's size
//! patch = @shadow:small main+0x21b7d4 0x1e220801 b:{lsmall} Shadow map: a quarter of the game's size (lights)
//! patch = @shadow:small main+0x6bdf00 0xb9578909 b:{ssmall} Static shadow map: a quarter of the game's size
    .text
    .p2align 4
half:
    fmov    s2, #0.5
    b       scale
small:
    fmov    s2, #0.25
scale:
    fmul    s0, s0, s2
    fmul    s1, s0, s1
    b       main_196da8

lhalf:
    fmov    s1, #0.5
    b       lscale
lsmall:
    fmov    s1, #0.25
lscale:
    fmul    s0, s0, s1
    fmul    s1, s0, s2
    b       main_21b7d8

shalf:
    ldr     w9, [x8, #6024]
    cmp     w9, #512
    b.lo    sdone
    lsr     w9, w9, #1
    b       main_6bdf04

ssmall:
    ldr     w9, [x8, #6024]
    cmp     w9, #512
    b.lo    sdone
    lsr     w9, w9, #2
    cmp     w9, #256
    mov     w10, #256
    csel    w9, w10, w9, lo
sdone:
    b       main_6bdf04
