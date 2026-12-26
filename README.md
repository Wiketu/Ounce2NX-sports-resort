# Ounce2NX — Nintendo Switch Sports Resort

Dedicated fork of [traumzip/Ounce2NX](https://github.com/traumzip/Ounce2NX) adding **SDK 23.5.0 runtime support**, a full **Nintendo Switch Sports Resort** (`04008E001F098000`, update `1.1.0` / `v65536`) Switch 1 profile, and a **parameterized RomFS shrinker** (`10.5 GB -> ~3.39 GB`).

> **Disclaimer:** This repository contains **zero copyrighted game files, firmware, keys, or artwork**. You must supply your own legally dumped game (`.nup` / unpacked `exefs` + `romfs`) and Switch `prod.keys`.

---

## Status

Tested on real **Nintendo Switch 1** hardware (Firmware `23.5.0`, Atmosphère `1.12`):

- Boots cleanly through intro video (`OpDemo.webm`), menus, Wuhu Island hub, **Table Tennis**, and **100-Pin Bowling** (verified 9,000+ frames, 0 crashes, ~250 MiB free RAM in 100-Pin Bowling).
- **Menus / Hub:** locked `30 FPS` (`1280x720` crisp UI + `768x432` 3D).
- **In-game (stock 460 MHz handheld, no overclock):** ~24–28 FPS (`36–41 ms/frame`).
- **Recommended:** Docked mode (`768 MHz` GPU) or `sys-clk` overclock (CPU `1785 MHz`, GPU `768–921 MHz`, MEM `1600+ MHz`) for locked `30 FPS`.

---

## What's Included

### 1. SDK 23.5.0 Runtime & Packager Additions
- **Low-address `patch-lo` cave (`src/runtime/boot.c`, `src/runtime/layout.c`):** Reserves a 2 MiB executable patch area right below `rtld`/`main` so ARM64 direct branches stay within ±128 MiB on large (>100 MiB) Switch 2 executables.
- **SDK 23+ video decoder ABI (`src/runtime/vdec.c`):** Adds hooks for SDK 23+ `nn::codec` VP9/VP8/AV1/H264 entry points (`Initialize*ByTransferMemory/RemoteMemory`, `ImageTilingMode`, `hk_event_v2`, `hk_pool_init_v2`).
- **SDK 23+ IPC & NSO support (`src/runtime/ipc.c`, `src/common/nso.c`):** Accepts NSO flag bits 6–7, stubs Switch 2 `chat:u` (GameChat), and handles `ISelfController` cmd `2400` and `IApplicationFunctions` cmd `321` as clean no-ops.
- **NVN / deko3d fixes (`src/runtime/nvn.c`, `src/runtime/nvn_dk.c`):** Raises tiled texture tracking tables (`RAW_MAX`/`NOCPU_MAX`) to `16384`, prevents monotonic NVN event deadlocks across queues (`ev_reset_addrs`), and adds dedicated-queue write support in `texel_queue()`.
- **DeviceSaveData & 16-language icon (`src/runtime/boot.c`, `scripts/pack-game.py`):** Configures NACP DeviceSaveData sizes, ensures the device save exists on boot, and copies the custom cover icon to all 16 Horizon OS language slots.

### 2. Sports Resort Profile (`games/sports-resort/`)
- **Boot & Switch 1 compatibility (`patches/05-boot.ini`):** HeapDef checks, NVN minor `< 40`, MiiModel data ID remap (`0x849 -> 0x809`), `nn::chat` stubs, `MountSaveDataReadOnly` Title ID remap, and movie audio-track skip (avoids Switch 2-only `auddmg:u` hang).
- **720p UI + Constant/Dynamic 3D Scene (`asm/50-scene-rate.s`):** Locks UI/HUD to native `1280x720` while driving only the 3D viewport (`main+0x6c78c8`) from Ounce2NX `render` / `dynamic` / `dynamic_floor`.
- **Native 30 FPS Real-Time Speed (`asm/60-frame-rate.s`):** Hooks all 4 frame-rate controller paths so `present interval = 2` stays locked and the game's delta-time runs at `1.0x` real-time speed.
- **NDSR Upscaler Replacement (`patches/40-upscaling.ini` + `custom_shaders/`):** Replaces all 20 Switch 2 neural compute shaders with fast Bilinear, Bilinear + Sharpening, and FSR 1 compute shaders (`srgbToLinear` output).
- **SMAA Anti-Aliasing Toggle (`patches/80-anti-aliasing.ini` + `custom_shaders/`):** Adds `Off` (default, ~9 ms faster per frame) / `Forced FXAA` / `Game's choice (SMAA)`.
- **Texture & BC6H Lightmap Cap (`asm/10-texture-cap.s`):** Caps regular textures (`128`/`256`/`512`) and huge `BC6H` radiosity lightmaps (up to `8192x8184` / `85 MiB` each) at 8× the cap (`1024`/`2048`/`4096`).
- **Dynamic & Static Shadow Scaling (`asm/70-shadow.s`):** Scales dynamic sun/light shadows (`1368 -> 688 / 344`) and `4096x4096` static shadow/ESM maps (`main+0x6bdf00` → `2048` / `1024`), saving **~120–150 MiB** of non-reclaimable GPU RAM on scene transitions.

### 3. Parameterized RomFS Shrinker (`tools/host/o2n_shrink_sports_resort.py`)
Shrinks a `10.5 GB` unpacked RomFS dump down to a single **`~3.39 GB`** `romfs.o2n-pack` (`< 4 GiB`, FAT32-safe):
- Strips unused voice/TTS language files via `--lang` (18 languages supported, e.g. `es-ES,en-US` or `all`).
- Losslessly strips oversized top mip levels from Switch 2 `Tex/*.bntx.zs` and `RBake_Scene_*.bntx.zs` while updating `ResourceSizeTable` automatically.
- Leaves `Movie/` untouched so `movies.pack` continues to match 100% of ranges.

---

## Quick Setup Guide (Using Your Own Dump)

### 1. Shrink RomFS & Pack `romfs.o2n-pack`
```bash
# Example: Spanish (Spain) + English fallback, 256 texture cap, 2048 lightmap cap
python3 tools/host/o2n_shrink_sports_resort.py \
    /path/to/dump/base/romfs \
    /path/to/output_slim \
    --lang es-ES,en-US \
    --tex-cap 256 \
    --rbake-cap 2048 \
    --pack
```
Supported `--lang` values: `all`, `es-ES`, `es-419`, `en-US`, `en-GB`, `fr-FR`, `fr-CA`, `de-DE`, `it-IT`, `nl-NL`, `pt-PT`, `pt-BR`, `ja-JP`, `ko-KR`, `zh-CN`, `zh-TW`, `pl-PL`, `ru-RU`, `th-TH`.

### 2. Re-encode Movies (`movies.pack`)
Use Ounce2NX's movie helper at `768x432` / `30 fps` so intro/background WebM clips decode smoothly on Switch 1 CPU:
```bash
python3 tools/host/o2n_movies.py /path/to/dump/base/romfs /path/to/movies.pack --max 768x432 --fps 30
```

### 3. Build Shader Pack (`shaders.pack` + `shaders.fix.pack`)
```bash
python3 tools/shaders/o2n_shbuild.py \
    --profile games/sports-resort \
    --pack /path/to/shaders.pack \
    --fix-pack \
    /path/to/sh_extract /path/to/sh_work
```

### 4. Build the Switch 1 Launcher NSP
Create `games/sports-resort/local.ini` (git-ignored) pointing to your dump (and optional 256×256 `icon = /path/to/icon.jpg`), then run:
```bash
O2N_KEYS=/path/to/prod.keys make game PROFILE=games/sports-resort
```

### 5. SD Card Layout & Recommended `settings.ini`
Copy `base/exefs/`, `romfs.o2n-pack/`, `movies.pack`, `shaders.pack`, `shaders.fix.pack`, and `game.ini` into `sdmc:/switch/ounce2nx/games/sports-resort/`, and use this in `sdmc:/switch/ounce2nx/settings.ini`:

```ini
render = 768x432
dynamic = on
dynamic_floor = 512x288
upscaling = bilinear
texture_size = 128
fps_limit = 30
ram_compression = on
diagnostics = off
```

See [games/sports-resort/README.md](games/sports-resort/README.md) for full profile notes.

---

## Credits
Built on [Ounce2NX](https://github.com/traumzip/Ounce2NX) by `traumzip` and contributors.
