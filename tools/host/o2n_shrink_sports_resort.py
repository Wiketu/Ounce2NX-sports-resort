#!/usr/bin/env python3
"""Shrink Nintendo Switch Sports Resort RomFS for Switch 1 (Ounce2NX).

Reduces the ~10.5 GB Switch 2 RomFS down to ~3.2-4.2 GB (fitting in a single
<4 GiB FAT32-friendly romfs.o2n-pack part) by:
  1. Losslessly stripping oversized top mip levels from Switch 2 BNTX textures
     in Tex/*.bntx.zs (BC1-BC5, BC7, ASTC) and BC6H radiosity lightmaps
     (Tex/RBake_Scene_*.bntx.zs, up to 8192x8184 / 85 MiB each), updating
     BRTI, BRTD, mip pointer arrays, and the _RLT relocation table cleanly.
  2. Updating System/Resource/ResourceSizeTable.*.rsizetable.zs (RESTBL) so
     the game allocates smaller temporary decompression buffers on Switch 1.
  3. Optionally stripping unused voice & TTS language packs from Voice/ and
     VoiceText/ via --lang (e.g. --lang es-ES, --lang en-US, --lang es-ES,en-US).
  4. Leaving Movie/ untouched so movies.pack keeps matching 100% of ranges.
  5. Optionally packing the shrunk RomFS into romfs.o2n-pack (--pack).

Works with Python 3.14+ built-in compression.zstd, or the zstandard pip
package, or the zstd CLI as fallback.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import shutil
import struct
import subprocess
import sys
import time
import zlib

# --- Zstd backend (Python 3.14 stdlib -> zstandard -> zstd CLI) -------------
_ZSTD_MODE = None
try:
    from compression import zstd as _py314_zstd
    _ZSTD_MODE = "stdlib"
except ImportError:
    try:
        import zstandard as _pip_zstd
        _ZSTD_MODE = "pip"
    except ImportError:
        if shutil.which("zstd"):
            _ZSTD_MODE = "cli"


def zstd_decompress(data: bytes) -> bytes:
    if _ZSTD_MODE == "stdlib":
        return _py314_zstd.decompress(data)
    if _ZSTD_MODE == "pip":
        return _pip_zstd.ZstdDecompressor().decompress(data)
    if _ZSTD_MODE == "cli":
        return subprocess.check_output(["zstd", "-dc"], input=data)
    raise RuntimeError("No zstd backend available (need Python 3.14+, pip zstandard, or zstd CLI)")


def zstd_compress(data: bytes, level: int = 6) -> bytes:
    if _ZSTD_MODE == "stdlib":
        return _py314_zstd.compress(data, level=level)
    if _ZSTD_MODE == "pip":
        return _pip_zstd.ZstdCompressor(level=level).compress(data)
    if _ZSTD_MODE == "cli":
        return subprocess.check_output(["zstd", f"-{level}", "-c"], input=data)
    raise RuntimeError("No zstd backend available")


# --- Language tables --------------------------------------------------------
VOICE_PREFIXES = {
    "CNzh", "EUde", "EUes", "EUfr", "EUit", "EUnl", "EUpt",
    "JPja", "KRko", "TWzh", "USen", "USes", "USfr", "USpt",
}
TTS_DIRS = {
    "BPT", "BRE", "CFR", "CHI", "DUT", "ENG", "ESP", "FRE", "GER",
    "ITA", "JPN", "KOR", "POL", "POR", "RUS", "SPA", "THA", "TWN",
}

# Maps friendly ISO/Switch codes -> (set of Voice prefixes, set of TTS dir codes)
LANG_MAP = {
    "es-es": ({"EUes"}, {"ESP"}),
    "eues":  ({"EUes"}, {"ESP"}),
    "esp":   ({"EUes"}, {"ESP"}),
    "es-419": ({"USes"}, {"SPA"}),
    "es-mx": ({"USes"}, {"SPA"}),
    "uses":  ({"USes"}, {"SPA"}),
    "spa":   ({"USes"}, {"SPA"}),
    "es":    ({"EUes", "USes"}, {"ESP", "SPA"}),

    "en-us": ({"USen"}, {"ENG"}),
    "usen":  ({"USen"}, {"ENG"}),
    "eng":   ({"USen"}, {"ENG"}),
    "en-gb": ({"USen"}, {"BRE"}),
    "euen":  ({"USen"}, {"BRE"}),
    "bre":   ({"USen"}, {"BRE"}),
    "en":    ({"USen"}, {"ENG", "BRE"}),

    "fr-fr": ({"EUfr"}, {"FRE"}),
    "eufr":  ({"EUfr"}, {"FRE"}),
    "fre":   ({"EUfr"}, {"FRE"}),
    "fr-ca": ({"USfr"}, {"CFR"}),
    "usfr":  ({"USfr"}, {"CFR"}),
    "cfr":   ({"USfr"}, {"CFR"}),
    "fr":    ({"EUfr", "USfr"}, {"FRE", "CFR"}),

    "de-de": ({"EUde"}, {"GER"}),
    "de":    ({"EUde"}, {"GER"}),
    "eude":  ({"EUde"}, {"GER"}),
    "ger":   ({"EUde"}, {"GER"}),

    "it-it": ({"EUit"}, {"ITA"}),
    "it":    ({"EUit"}, {"ITA"}),
    "euit":  ({"EUit"}, {"ITA"}),
    "ita":   ({"EUit"}, {"ITA"}),

    "nl-nl": ({"EUnl"}, {"DUT"}),
    "nl":    ({"EUnl"}, {"DUT"}),
    "eunl":  ({"EUnl"}, {"DUT"}),
    "dut":   ({"EUnl"}, {"DUT"}),

    "pt-pt": ({"EUpt"}, {"POR"}),
    "eupt":  ({"EUpt"}, {"POR"}),
    "por":   ({"EUpt"}, {"POR"}),
    "pt-br": ({"USpt"}, {"BPT"}),
    "uspt":  ({"USpt"}, {"BPT"}),
    "bpt":   ({"USpt"}, {"BPT"}),
    "pt":    ({"EUpt", "USpt"}, {"POR", "BPT"}),

    "ja-jp": ({"JPja"}, {"JPN"}),
    "ja":    ({"JPja"}, {"JPN"}),
    "jp":    ({"JPja"}, {"JPN"}),
    "jpja":  ({"JPja"}, {"JPN"}),
    "jpn":   ({"JPja"}, {"JPN"}),

    "ko-kr": ({"KRko"}, {"KOR"}),
    "ko":    ({"KRko"}, {"KOR"}),
    "krko":  ({"KRko"}, {"KOR"}),
    "kor":   ({"KRko"}, {"KOR"}),

    "zh-cn": ({"CNzh"}, {"CHI"}),
    "cnzh":  ({"CNzh"}, {"CHI"}),
    "chi":   ({"CNzh"}, {"CHI"}),
    "zh-tw": ({"TWzh"}, {"TWN"}),
    "twzh":  ({"TWzh"}, {"TWN"}),
    "twn":   ({"TWzh"}, {"TWN"}),
    "zh":    ({"CNzh", "TWzh"}, {"CHI", "TWN"}),

    "pl-pl": ({"USen"}, {"POL"}),
    "pl":    ({"USen"}, {"POL"}),
    "pol":   ({"USen"}, {"POL"}),
    "ru-ru": ({"USen"}, {"RUS"}),
    "ru":    ({"USen"}, {"RUS"}),
    "rus":   ({"USen"}, {"RUS"}),
    "th-th": ({"USen"}, {"THA"}),
    "th":    ({"USen"}, {"THA"}),
    "tha":   ({"USen"}, {"THA"}),
}


def parse_langs(spec: str):
    """Return (keep_all: bool, voice_set: set[str], tts_set: set[str])."""
    toks = [t.strip().lower() for t in spec.split(",") if t.strip()]
    if not toks or "all" in toks:
        return True, set(VOICE_PREFIXES), set(TTS_DIRS)
    voices, tts = set(), set()
    for t in toks:
        if t not in LANG_MAP:
            valid = ", ".join(sorted(k for k in LANG_MAP if "-" in k or len(k) == 2))
            raise SystemExit(f"Unknown language '{t}'. Examples: all, {valid}")
        v, d = LANG_MAP[t]
        voices |= v
        tts |= d
    return False, voices, tts


def should_skip_lang_file(rel_posix: str, keep_all: bool, keep_voices: set, keep_tts: set) -> bool:
    if keep_all:
        return False
    parts = rel_posix.split("/")
    if len(parts) >= 3 and parts[0] == "Voice" and parts[1] == "Resource":
        fn = parts[-1]
        prefix = fn.split("_", 1)[0]
        if prefix in VOICE_PREFIXES and prefix not in keep_voices:
            return True
    elif len(parts) >= 3 and parts[0] == "VoiceText" and parts[1] == "vt":
        d = parts[2]
        if d in TTS_DIRS and d not in keep_tts:
            return True
    elif len(parts) == 2 and parts[0] == "VoiceText":
        fn = parts[1].lower()
        if fn.startswith("userdict_") and fn.endswith(".csv"):
            code = fn[len("userdict_"):-len(".csv")].upper()
            if code in TTS_DIRS and code not in keep_tts:
                return True
    return False


# --- Switch 2 BNTX mip-level stripper ---------------------------------------
ASTC_WH = [
    (4, 4), (5, 4), (5, 5), (6, 5), (6, 6), (8, 5), (8, 6),
    (8, 8), (10, 5), (10, 6), (10, 8), (10, 10), (12, 10), (12, 12),
]


def fmt_block(fmt: int):
    ch = fmt >> 8
    if ch in (0x1a, 0x1d):
        return (4, 4, 8)
    if ch in (0x1b, 0x1c, 0x1e, 0x1f, 0x20):
        return (4, 4, 16)
    if 0x2d <= ch <= 0x3a:
        bw, bh = ASTC_WH[ch - 0x2d]
        return (bw, bh, 16)
    return None


def shrink_bntx(data: bytes, tex_cap: int, rbake_cap: int):
    """Strip top mip levels of a single-texture Switch 2 BNTX.
    Returns (new_bytes, old_dim_str, new_dim_str) or None if unchanged/unsupported.
    """
    if len(data) < 0x100 or data[:4] != b"BNTX":
        return None
    tex_cnt, info_arr_off, data_blk_off = struct.unpack_from("<IQQ", data, 0x24)
    if tex_cnt != 1:
        return None
    rlt_off, file_sz = struct.unpack_from("<II", data, 0x18)
    if file_sz != len(data) or rlt_off >= len(data) or data[rlt_off:rlt_off + 4] != b"_RLT":
        return None
    if data_blk_off + 16 > len(data) or data[data_blk_off:data_blk_off + 4] != b"BRTD":
        return None
    brti_off = struct.unpack_from("<Q", data, info_arr_off)[0]
    if brti_off + 0x80 > len(data) or data[brti_off:brti_off + 4] != b"BRTI":
        return None

    flags = data[brti_off + 0x10]
    dim = data[brti_off + 0x11]
    tile = struct.unpack_from("<H", data, brti_off + 0x12)[0]
    mips = struct.unpack_from("<H", data, brti_off + 0x16)[0]
    samples = struct.unpack_from("<H", data, brti_off + 0x18)[0]
    fmt = struct.unpack_from("<I", data, brti_off + 0x1c)[0]
    w, h, depth, layers = struct.unpack_from("<IIII", data, brti_off + 0x24)
    blk_layout = struct.unpack_from("<I", data, brti_off + 0x34)[0]
    img_sz = struct.unpack_from("<I", data, brti_off + 0x50)[0]
    surf_dim = data[brti_off + 0x5c]
    mip_ptr_off = struct.unpack_from("<Q", data, brti_off + 0x70)[0]

    if not (flags & 1) or dim != 2 or tile != 0 or surf_dim != 1:
        return None
    if depth != 1 or layers != 1 or samples != 1 or mips < 2 or mips > 16:
        return None
    if (blk_layout & 0xff0) != 0:
        return None
    blk = fmt_block(fmt)
    if not blk:
        return None
    bw, bh, bb = blk
    ch = fmt >> 8
    cap = rbake_cap if ch == 0x1f else tex_cap
    if cap <= 0:
        return None

    cap_log = (cap - 1).bit_length()
    w_log = (w - 1).bit_length() if w > 1 else 0
    h_log = (h - 1).bit_length() if h > 1 else 0
    hi_log, lo_log = max(w_log, h_log), min(w_log, h_log)
    eff_cap = cap_log
    # Preserve elongated 4:1+ textures on their shortest side (matching 10-texture-cap.s)
    if ch != 0x1f and (hi_log - lo_log) >= 2:
        eff_cap = max(eff_cap, min(10, cap_log + (hi_log - lo_log)))
    drop = min(max(0, hi_log - eff_cap), mips - 1)
    if drop <= 0:
        return None

    blk_h = blk_layout & 0xf
    offs = [struct.unpack_from("<Q", data, mip_ptr_off + m * 8)[0] for m in range(mips)]
    base_data = offs[0]
    tot = 0
    cut = 0
    new_bh = blk_h
    for m in range(mips):
        mw = max(1, w >> m)
        mh = max(1, h >> m)
        gobs_y = ((mh + bh - 1) // bh + 7) // 8
        bh_m = blk_h
        while bh_m > 0 and gobs_y <= (1 << (bh_m - 1)):
            bh_m -= 1
        align = 1 << bh_m
        gobs_y = (gobs_y + align - 1) & ~(align - 1)
        gobs_x = (((mw + bw - 1) // bw) * bb + 63) // 64
        sz = gobs_x * gobs_y * 512
        if offs[m] != base_data + tot:
            return None
        if m == drop:
            new_bh = bh_m
        if m < drop:
            cut += sz
        tot += sz
    if tot != img_sz or base_data + img_sz > rlt_off:
        return None

    new_w = max(1, w >> drop)
    new_h = max(1, h >> drop)
    new_mips = mips - drop
    new_img_sz = img_sz - cut
    new_data_end = base_data + new_img_sz
    new_rlt_off = (new_data_end + 0xfff) & ~0xfff

    head = bytearray(data[:base_data])
    struct.pack_into("<H", head, brti_off + 0x16, new_mips)
    struct.pack_into("<II", head, brti_off + 0x24, new_w, new_h)
    struct.pack_into("<I", head, brti_off + 0x34, (blk_layout & ~0xf) | new_bh)
    struct.pack_into("<I", head, brti_off + 0x50, new_img_sz)
    for m in range(new_mips):
        struct.pack_into("<Q", head, mip_ptr_off + m * 8, offs[m + drop] - cut)
    for m in range(new_mips, mips):
        struct.pack_into("<Q", head, mip_ptr_off + m * 8, 0)

    new_brtd_sz = new_rlt_off - data_blk_off
    struct.pack_into("<Q", head, data_blk_off + 8, new_brtd_sz)

    rlt = bytearray(data[rlt_off:])
    struct.pack_into("<I", rlt, 4, new_rlt_off)
    sec_cnt = struct.unpack_from("<I", rlt, 8)[0]
    found_data_sec = False
    total_entries = 0
    for s in range(sec_cnt):
        so = 0x10 + s * 0x18
        _ptr, pos, _sz, _eidx, ecnt = struct.unpack_from("<QIIII", rlt, so)
        total_entries += ecnt
        if pos == data_blk_off:
            struct.pack_into("<I", rlt, so + 12, new_brtd_sz)
            found_data_sec = True
    if not found_data_sec:
        return None

    ent_base = 0x10 + sec_cnt * 0x18
    found_mip_ent = False
    for e in range(total_entries):
        eo = ent_base + e * 8
        epos, scnt, ocnt, _pcnt = struct.unpack_from("<IHBB", rlt, eo)
        if epos == mip_ptr_off and scnt == 1 and ocnt == mips:
            struct.pack_into("<B", rlt, eo + 6, new_mips)
            found_mip_ent = True
            break
    if not found_mip_ent:
        return None

    new_file_sz = new_rlt_off + len(rlt)
    struct.pack_into("<II", head, 0x18, new_rlt_off, new_file_sz)
    pad = b"\x00" * (new_rlt_off - new_data_end)
    out = bytes(head) + data[base_data + cut : base_data + img_sz] + pad + bytes(rlt)
    return out, f"{w}x{h}", f"{new_w}x{new_h}"


def update_rstb(src_path: str, dst_path: str, size_updates: dict, zstd_level: int) -> int:
    """Update RESTBL CRC32 entries for shrunk .bntx files (key: canonical path without .zs)."""
    raw = zstd_decompress(open(src_path, "rb").read())
    if raw[:6] != b"RESTBL":
        shutil.copy2(src_path, dst_path)
        return 0
    ver, _str_sz, crc_cnt, _name_cnt = struct.unpack_from("<IIII", raw, 6)
    if ver != 1:
        shutil.copy2(src_path, dst_path)
        return 0
    buf = bytearray(raw)
    crc_updates = {
        zlib.crc32(k.encode("utf-8")) & 0xffffffff: v for k, v in size_updates.items()
    }
    updated = 0
    off = 22
    for i in range(crc_cnt):
        c, old_rstb = struct.unpack_from("<II", buf, off + i * 8)
        if c in crc_updates:
            old_dec, new_dec = crc_updates[c]
            overhead = max(old_rstb - old_dec, 312)
            new_rstb = ((new_dec + overhead + 7) & ~7)
            if new_rstb < old_rstb:
                struct.pack_into("<I", buf, off + i * 8 + 4, new_rstb)
                updated += 1
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    open(dst_path, "wb").write(zstd_compress(bytes(buf), level=zstd_level))
    return updated


def link_or_copy(src: str, dst: str, use_hardlink: bool):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    if use_hardlink:
        try:
            os.link(src, dst)
            return
        except OSError:
            pass
    shutil.copy2(src, dst)


def process_bntx_task(args):
    src, dst, rel_posix, tex_cap, rbake_cap, zstd_level, dry_run, use_hardlink = args
    orig_sz = os.path.getsize(src)
    try:
        raw = open(src, "rb").read()
        dec = zstd_decompress(raw)
    except Exception:
        if not dry_run:
            link_or_copy(src, dst, use_hardlink)
        return ("unchanged", rel_posix, orig_sz, orig_sz, 0, 0)

    res = shrink_bntx(dec, tex_cap=tex_cap, rbake_cap=rbake_cap)
    if res is None:
        if not dry_run:
            link_or_copy(src, dst, use_hardlink)
        return ("unchanged", rel_posix, orig_sz, orig_sz, 0, 0)

    new_dec, _old_dim, _new_dim = res
    if dry_run:
        # Fast estimate of compressed size proportional to decompressed ratio
        est_sz = max(512, int(orig_sz * (len(new_dec) / max(1, len(dec)))))
        return ("shrunk", rel_posix, orig_sz, est_sz, len(dec), len(new_dec))

    comp = zstd_compress(new_dec, level=zstd_level)
    if len(comp) >= orig_sz:
        link_or_copy(src, dst, use_hardlink)
        return ("unchanged", rel_posix, orig_sz, orig_sz, 0, 0)

    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, "wb").write(comp)
    return ("shrunk", rel_posix, orig_sz, len(comp), len(dec), len(new_dec))


def main():
    ap = argparse.ArgumentParser(
        description="Shrink Nintendo Switch Sports Resort RomFS & optionally build romfs.o2n-pack.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  # Keep Spanish (Spain) only, cap textures at 256, lightmaps at 2048, and build romfs.o2n-pack:
  python3 tools/host/o2n_shrink_sports_resort.py dump/base/romfs out_slim --lang es-ES --tex-cap 256 --rbake-cap 2048 --pack

  # Keep English + Spanish (LA), higher texture detail (512):
  python3 tools/host/o2n_shrink_sports_resort.py dump/base/romfs out_slim --lang en-US,es-419 --tex-cap 512 --rbake-cap 2048 --pack

  # Dry-run size estimate without writing files:
  python3 tools/host/o2n_shrink_sports_resort.py dump/base/romfs out_slim --lang es-ES --dry-run
""",
    )
    ap.add_argument("input_romfs", help="Source romfs directory (e.g. dump/base/romfs)")
    ap.add_argument("output_dir", help="Destination directory (writes <out>/romfs and optionally <out>/romfs.o2n-pack)")
    ap.add_argument("--lang", default="all",
                    help="Comma-separated languages to keep in Voice/ & VoiceText/ (default: all). "
                         "Examples: es-ES, es-419, en-US, fr-FR, de-DE, it-IT, ja-JP, es-ES,en-US")
    ap.add_argument("--tex-cap", type=int, default=256,
                    help="Max side for regular Tex/*.bntx.zs textures (default: 256; 128/256/512, 0=keep full)")
    ap.add_argument("--rbake-cap", type=int, default=2048,
                    help="Max side for BC6H RBake_Scene_* lightmaps (default: 2048; 1024/2048/4096, 0=keep full)")
    ap.add_argument("--zstd-level", type=int, default=6, help="Zstd compression level (default: 6)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4)),
                    help="Parallel worker threads (default: CPU count)")
    ap.add_argument("--no-hardlink", action="store_true",
                    help="Copy untouched files instead of hardlinking (hardlinks are instant on same drive)")
    ap.add_argument("--pack", action="store_true",
                    help="Also build <output_dir>/romfs.o2n-pack via tools/host/o2n_romfs_pack.py")
    ap.add_argument("--pack-script", default=None,
                    help="Path to o2n_romfs_pack.py (auto-detected next to this script)")
    ap.add_argument("--dry-run", action="store_true", help="Estimate savings without writing any files")
    args = ap.parse_args()

    if not _ZSTD_MODE:
        raise SystemExit("ERROR: No zstd backend found. Use Python 3.14+, `pip install zstandard`, or install `zstd`.")

    in_romfs = os.path.abspath(args.input_romfs)
    if os.path.isdir(os.path.join(in_romfs, "romfs")):
        in_romfs = os.path.join(in_romfs, "romfs")
    if not os.path.isdir(os.path.join(in_romfs, "Tex")):
        raise SystemExit(f"ERROR: '{in_romfs}' does not look like a Sports Resort romfs folder (missing Tex/)")

    out_dir = os.path.abspath(args.output_dir)
    out_romfs = os.path.join(out_dir, "romfs")
    if not args.dry_run and os.path.normcase(out_romfs) == os.path.normcase(in_romfs):
        raise SystemExit("ERROR: output romfs must not overwrite input romfs in place!")

    keep_all, keep_voices, keep_tts = parse_langs(args.lang)
    print(f"o2n_shrink_sports_resort (zstd={_ZSTD_MODE}, jobs={args.jobs}, dry_run={args.dry_run})")
    print(f"  Input:     {in_romfs}")
    print(f"  Output:    {out_romfs}")
    print(f"  Languages: {'ALL' if keep_all else f'Voice={sorted(keep_voices)} TTS={sorted(keep_tts)}'}")
    print(f"  Caps:      tex={args.tex_cap}, rbake(BC6H)={args.rbake_cap}")

    t0 = time.time()
    total_in = 0
    total_out = 0
    lang_skipped_files = 0
    lang_skipped_bytes = 0
    bntx_tasks = []
    rstb_files = []
    other_files = []

    for root, _dirs, files in os.walk(in_romfs):
        for fn in files:
            src = os.path.join(root, fn)
            rel = os.path.relpath(src, in_romfs)
            rel_posix = rel.replace(os.sep, "/")
            sz = os.path.getsize(src)
            total_in += sz

            if should_skip_lang_file(rel_posix, keep_all, keep_voices, keep_tts):
                lang_skipped_files += 1
                lang_skipped_bytes += sz
                continue

            dst = os.path.join(out_romfs, rel)
            if rel_posix.startswith("Tex/") and fn.endswith(".bntx.zs") and (args.tex_cap > 0 or args.rbake_cap > 0):
                bntx_tasks.append((src, dst, rel_posix, args.tex_cap, args.rbake_cap,
                                   args.zstd_level, args.dry_run, not args.no_hardlink))
            elif rel_posix.startswith("System/Resource/ResourceSizeTable.") and fn.endswith(".rsizetable.zs"):
                rstb_files.append((src, dst, rel_posix, sz))
            else:
                other_files.append((src, dst, sz))

    print(f"  Scanned {len(bntx_tasks) + len(other_files) + len(rstb_files) + lang_skipped_files} files "
          f"({total_in / 1048576:.1f} MiB / {total_in / 1e9:.2f} GB)")
    if lang_skipped_files:
        print(f"  Stripping {lang_skipped_files} unused language files (-{lang_skipped_bytes / 1048576:.1f} MiB)")

    # Copy/hardlink non-Tex files
    for src, dst, sz in other_files:
        total_out += sz
        if not args.dry_run:
            link_or_copy(src, dst, not args.no_hardlink)

    # Process Tex/*.bntx.zs in parallel
    tex_in = 0
    tex_out = 0
    shrunk_cnt = 0
    size_updates = {}
    done = 0
    n_bntx = len(bntx_tasks)
    print(f"  Processing {n_bntx} Tex/*.bntx.zs files...")
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futs = [ex.submit(process_bntx_task, task) for task in bntx_tasks]
        for f in as_completed(futs):
            status, rel_posix, osz, nsz, odec, ndec = f.result()
            tex_in += osz
            tex_out += nsz
            total_out += nsz
            if status == "shrunk":
                shrunk_cnt += 1
                size_updates[rel_posix[:-3]] = (odec, ndec)  # strip .zs for RESTBL key
            done += 1
            if done % 2000 == 0 or done == n_bntx:
                print(f"    [{done}/{n_bntx}] shrunk={shrunk_cnt}, Tex: {tex_in/1048576:.1f} -> {tex_out/1048576:.1f} MiB",
                      flush=True)

    # Update ResourceSizeTable.*.rsizetable.zs
    for src, dst, rel_posix, sz in rstb_files:
        if args.dry_run:
            total_out += sz
        else:
            n_upd = update_rstb(src, dst, size_updates, args.zstd_level)
            nsz = os.path.getsize(dst)
            total_out += nsz
            print(f"  Updated {rel_posix}: {n_upd} RESTBL entries updated")

    dt = time.time() - t0
    saved = total_in - total_out
    print("\n=== SUMMARY ===")
    print(f"  Original RomFS: {total_in / 1048576:8.1f} MiB ({total_in / 1e9:.2f} GB)")
    print(f"  Shrunk RomFS:   {total_out / 1048576:8.1f} MiB ({total_out / 1e9:.2f} GB){' [ESTIMATE]' if args.dry_run else ''}")
    print(f"  Saved:          {saved / 1048576:8.1f} MiB ({saved / 1e9:.2f} GB, {saved * 100.0 / max(1, total_in):.1f}%)")
    print(f"    Languages:   -{lang_skipped_bytes / 1048576:.1f} MiB ({lang_skipped_files} files)")
    print(f"    Textures:    -{(tex_in - tex_out) / 1048576:.1f} MiB ({shrunk_cnt}/{n_bntx} shrunk)")
    print(f"  Elapsed:        {dt:.1f} s")

    if args.pack and not args.dry_run:
        pack_py = args.pack_script
        if not pack_py:
            cand = os.path.join(os.path.dirname(os.path.abspath(__file__)), "o2n_romfs_pack.py")
            if os.path.isfile(cand):
                pack_py = cand
        if not pack_py or not os.path.isfile(pack_py):
            raise SystemExit("ERROR: --pack requested but o2n_romfs_pack.py not found (pass --pack-script)")
        out_pack = os.path.join(out_dir, "romfs.o2n-pack")
        print(f"\nPacking {out_romfs} -> {out_pack} ...")
        subprocess.check_call([sys.executable, pack_py, out_romfs, out_pack])
        print(f"Built {out_pack}!")


if __name__ == "__main__":
    main()
