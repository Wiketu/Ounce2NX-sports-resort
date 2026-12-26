// Nintendo Switch Sports Resort: native FPS limit through the game's frame
// rate controller so 30 FPS runs at full 1.0x speed in every sport.
// Source of patches/60-frame-rate.ini: run scripts/o2n_cave.py on this file.

//! base = 0x700
//! patch = main+0x33b7b8 0x29402e88 b:{fps_range} Frame rate: raise dynamic interval floor
//! patch = main+0x33b814 0x52800788 b:{fps_clamp} Frame rate: clamp chosen present interval
//! patch = main+0x33b838 0xb9405a95 b:{fps_fixed} Frame rate: cap fixed-rate branch FPS
//! patch = main+0x33bb50 0x2a0203f4 b:{fps_set} Frame rate: cap SetTargetFrameRate FPS
//! scene_size = cave+0x6fc 0x0 0x0 interval Frame rate: least present interval from FPS limit
    .text
    .p2align 4
fps_range:
    ldp     w8, w11, [x20]          // replaced: least, most
    ldr     w9, fps_range - 4       // interval (0 = none, 2 = 30 fps, 3 = 20 fps)
    cbz     w9, 1f
    cmp     w8, w9
    csel    w8, w9, w8, lt
    cmp     w11, w9
    csel    w11, w9, w11, lt
1:  b       main_33b7bc

fps_clamp:
    ldr     w9, fps_range - 4
    cbz     w9, 1f
    cmp     w21, w9
    csel    w21, w9, w21, lt        // never drop below interval (even via 0x33bb14)
1:  mov     w8, #60                 // replaced instruction
    b       main_33b818

fps_fixed:
    ldr     w21, [x20, #88]         // replaced: target fps
    ldr     w9, fps_range - 4
    cbz     w9, 1f
    mov     w8, #60
    udiv    w8, w8, w9              // max_fps = 60 / interval
    cmp     w21, w8
    csel    w21, w8, w21, gt
    ldr     w10, [x20, #72]         // current present interval
    cmp     w10, w9
    csel    w10, w9, w10, lt
    str     w10, [x20, #72]
1:  b       main_33b83c

fps_set:
    mov     w20, w2                 // replaced: target fps
    ldr     w9, fps_range - 4
    cbz     w9, 1f
    mov     w10, #60
    udiv    w10, w10, w9            // max_fps = 60 / interval
    cmp     w20, w10
    csel    w20, w10, w20, gt
1:  b       main_33bb54
