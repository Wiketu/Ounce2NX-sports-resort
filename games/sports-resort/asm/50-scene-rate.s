// Nintendo Switch Sports Resort: 720p menus/UI + constant 3D scene resolution.
// Source of patches/50-scene-rate.ini: run scripts/o2n_cave.py on this file.
//
// 1) main+0x139638 computes the picture/UI view size from the base size
//    (1920x1080) multiplied by the game's dynamic ratio. Clamping it to
//    1280x720 keeps menus, text and HUD crisp at native Switch 1 720p with
//    zero fluctuation.
// 2) main+0x6c78c8 (inside 0x6c7830, the 3D layer & NDSR input-size
//    calculator) applies the game's fluctuating 3D scale (0.333..0.833) on
//    top of the view size. Replacing (s0, s1) with live_size / view_size
//    locks the 3D scene to the exact `render =` (or runtime `dynamic`) size.

//! base = 0x680
//! size_step = 32x18
//! patch = main+0x139638 0x1e220802 b:{pic_720p} Picture/UI resolution: lock to 720p (1280x720)
//! patch = main+0x6c78c8 0x3965814a b:{scene_3d} 3D scene resolution: constant from render setting
//! scene_size = cave+0x670 0x0 0x0 live.lo Live scene size address, low half
//! scene_size = cave+0x674 0x0 0x0 live.hi Live scene size address, high half
    .text
    .p2align 4
pic_720p:
    movz    w12, #0x44a0, lsl #16   // 1280.0f
    fmov    s4, w12
    movz    w12, #0x4434, lsl #16   // 720.0f
    fmov    s5, w12
    fminnm  s2, s2, s4              // picture width  <= 1280
    fminnm  s3, s3, s5              // picture height <= 720
    b       main_139640

scene_3d:
    ldr     x11, pic_720p - 0x10    // live scene size pointer (cave+0x670)
    cbz     x11, 1f
    ldr     x11, [x11]              // low 32: w, high 32: h
    mov     w12, w11
    cbz     w12, 1f
    lsr     x11, x11, #32
    cbz     w11, 1f
    fcmp    s4, #0.0
    b.le    1f
    fcmp    s5, #0.0
    b.le    1f
    ucvtf   s6, w12                 // float(live_w)
    ucvtf   s7, w11                 // float(live_h)
    fdiv    s6, s6, s4              // live_w / view_w
    fdiv    s7, s7, s5              // live_h / view_h
    fmov    s4, #1.0
    fminnm  s0, s6, s4              // s0 = min(1.0, live_w / view_w)
    fminnm  s1, s7, s4              // s1 = min(1.0, live_h / view_h)
1:  ldrb    w10, [x10, #2400]       // replaced instruction
    b       main_6c78cc
