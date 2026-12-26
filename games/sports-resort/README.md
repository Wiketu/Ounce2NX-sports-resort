# Nintendo Switch Sports Resort (Ounce2NX Profile)

Profile for **Nintendo Switch Sports Resort** (`04008E001F098000`, update `1.1.0` / `v65536`, SDK `23.5.0`) on Nintendo Switch 1 via Ounce2NX.

## Highlights

- **Boot & Switch 1 compatibility (`patches/05-boot.ini`):** HeapDef size checks, NVN minor version `< 40`, Switch 1 MiiModel data ID (`0x849 -> 0x809`), `nn::chat` stubs, `MountSaveDataReadOnly` Title ID remap, and movie audio-track skip (avoids Switch 2-only `auddmg:u` hang).
- **720p UI + constant/dynamic 3D scene (`asm/50-scene-rate.s`):** Locks menus/HUD to crisp native `1280x720` while driving only the 3D scene resolution (`main+0x6c78c8`) from Ounce2NX `render` / `dynamic` / `dynamic_floor` (eliminating the game's internal dynamic resolution drops).
- **Native 30 FPS real-time speed (`asm/60-frame-rate.s`):** Hooks all 4 frame-rate controller paths (`0x33b7b8`, `0x33b814`, `0x33b838`, `0x33bb50`) so `present interval = 2` stays locked across every sport and the engine's delta-time multiplier runs at full `1.0x` speed.
- **NDSR upscaler replacement (`patches/40-upscaling.ini` + `custom_shaders/`):** Replaces all 20 Switch 2 `agl_ndsr.pck` neural compute shaders with fast Bilinear, Bilinear + Sharpening, and FSR 1 compute shaders including `srgbToLinear()` output conversion (5.6x faster GPU upscale, accurate colors).
- **SMAA Anti-Aliasing switch (`patches/80-anti-aliasing.ini`):** Adds `Off` / `Forced FXAA` / `Game's choice (SMAA)` options.
- **Texture & BC6H Lightmap Cap (`asm/10-texture-cap.s`):** Caps regular textures (`128`/`256`/`512`) and `BC6H` radiosity lightmaps (up to `8192x8184` / `85 MiB` each) at 8x the texture cap (`1024`/`2048`/`4096`), freeing ~200+ MiB RAM so heavy sports such as **100-Pin Bowling** run without running out of memory.
- **Shadow map scaling (`asm/70-shadow.s`):** Cuts dynamic sun/local shadow maps (`1368 -> 688 / 344`) and static shadow/ESM maps (`4096 -> 2048 / 1024`, `main+0x6bdf00`), freeing ~120–150 MiB of non-reclaimable GPU RAM on scene transitions (such as Wuhu Hub -> 100-Pin Bowling) and speeding up static shadow baking.

## Shrinking Your Dump (10.5 GB -> ~3.3 GB)

Use `tools/host/o2n_shrink_sports_resort.py` on your unpacked `.nup` / dump `base/romfs` folder to strip unused voice/TTS languages, losslessly trim oversized mip levels from `Tex/*.bntx.zs` and `RBake_Scene_*.bntx.zs` (updating `ResourceSizeTable` automatically), and pack the result into a single `< 4 GiB` `romfs.o2n-pack`:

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

Supported `--lang` values include `all`, `es-ES`, `es-419`, `en-US`, `en-GB`, `fr-FR`, `fr-CA`, `de-DE`, `it-IT`, `nl-NL`, `pt-PT`, `pt-BR`, `ja-JP`, `ko-KR`, `zh-CN`, `zh-TW`, `pl-PL`, `ru-RU`, `th-TH` (comma-separated).

`Movie/` files are left untouched so `movies.pack` (built with `o2n_movies.py --max 768x432 --fps 30`) continues to match 100% of movie ranges.

## Recommended `settings.ini`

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

> **Performance note:** Like *Donkey Kong Bananza*, overclocking via `sys-clk` (CPU `1785 MHz`, GPU `768-921 MHz`, MEM `1600+ MHz`) or docked mode (`768 MHz` GPU) is strongly recommended to hold locked 30 FPS at `768x432`. In stock handheld (`460 MHz` GPU), enable `dynamic = on` with `dynamic_floor = 512x288` (or `576x324`).
