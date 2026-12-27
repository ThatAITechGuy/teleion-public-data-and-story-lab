#!/usr/bin/env python3
"""Render and validate the compact 30s 1080p proof film Lake-Mead-Map-to-Ground.mp4."""

from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

GEO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = GEO_ROOT / "assets"
SRC_DIR = GEO_ROOT / "source"
FILMS_DIR = GEO_ROOT / "films"
WORK_RENDER = GEO_ROOT / "work" / "render_mead"
PUBLISH_CHECK = GEO_ROOT.parent / "publish" / "src" / "check.py"


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["nice", "-n", "12", *cmd], check=True, **kw)


def synth_ambient_bed(path: Path, duration_s: float = 30.0, sr: int = 48000) -> None:
    """Synthesize a clean, warm stereo ambient documentary pad + soft transition swells (zero deps)."""
    n_samples = int(round(duration_s * sr))
    freqs = [(65.41, 0.24), (98.00, 0.17), (130.81, 0.14), (196.00, 0.09), (246.94, 0.05), (293.66, 0.04)]
    swoosh_times = [6.0, 12.0, 19.0, 25.67]
    buf = bytearray(n_samples * 4)  # stereo 16-bit PCM

    # Simple deterministic LCG for gentle airy texture
    rng = 0x12345678
    lp_l = 0.0
    lp_r = 0.0
    for i in range(n_samples):
        t = i / sr
        # Overall gentle envelope (fade in 1.2s, fade out 2.0s)
        env = min(1.0, t / 1.2) * min(1.0, max(0.0, (duration_s - t) / 2.0))
        # Subtle breathing modulation
        breath = 0.78 + 0.22 * math.sin(2.0 * math.pi * 0.11 * t)
        # Chord swell during satellite reveal (12s-25s)
        lift = 1.0 + 0.22 * math.exp(-((t - 18.5) / 6.5) ** 2)

        sig_l = 0.0
        sig_r = 0.0
        for idx, (f, amp) in enumerate(freqs):
            detune = 1.0 + (0.0022 if idx % 2 == 0 else -0.0019)
            ph_l = 2.0 * math.pi * f * t
            ph_r = 2.0 * math.pi * (f * detune) * t + idx * 0.6
            sig_l += amp * math.sin(ph_l)
            sig_r += amp * math.sin(ph_r)

        # Gentle air / transition whoosh
        rng = (1664525 * rng + 1013904223) & 0xFFFFFFFF
        wn = ((rng >> 16) / 32768.0) - 1.0
        lp_l = lp_l * 0.96 + wn * 0.04
        lp_r = lp_r * 0.955 + wn * 0.045
        whoosh = 0.0
        for st in swoosh_times:
            dt = t - st
            if abs(dt) < 0.9:
                whoosh += 0.38 * math.exp(-(dt / 0.32) ** 2)

        out_l = (sig_l * 0.34 * breath * lift + lp_l * (0.06 + whoosh)) * env
        out_r = (sig_r * 0.34 * breath * lift + lp_r * (0.06 + whoosh)) * env
        il = max(-32767, min(32767, int(out_l * 32767.0)))
        ir = max(-32767, min(32767, int(out_r * 32767.0)))
        struct.pack_into("<hh", buf, i * 4, il, ir)

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(buf)


def build_voice_track(work: Path) -> Path:
    """Synthesize timed documentary narration cues via macOS say and mix cleanly into a 30.0s 48kHz WAV."""
    lines = [
        (0.5, "Across seven states, forty million people rely on water stored behind Hoover Dam."),
        (6.4, "Diving through five real elevation grids reveals the bleached mineral bathtub ring around Boulder Basin."),
        (12.4, "Compare July two thousand with July twenty twenty-two: capacity fell to twenty-seven percent, its lowest since nineteen thirty-seven."),
        (19.5, "In NASA's annual Landsat timelapse, the Overton Arm narrows and dry sediment deltas advance year after year."),
        (26.0, "Every ridge and capture date comes straight from public geographic records."),
    ]

    wavs = []
    for idx, (ts, text) in enumerate(lines, 1):
        aiff = work / f"vo_{idx}.aiff"
        wav = work / f"vo_{idx}.wav"
        subprocess.run(["say", "-v", "Daniel", "-r", "174", "-o", str(aiff), text], check=True)
        run([
            "ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "1",
            "-i", str(aiff), "-ar", "48000", "-ac", "2",
            "-af", "highpass=f=85,acompressor=threshold=-18dB:ratio=3:attack=8:release=120",
            str(wav),
        ])
        wavs.append((ts, wav))

    # Synthesize ambient bed
    bed = work / "ambient_bed.wav"
    synth_ambient_bed(bed, duration_s=30.0, sr=48000)

    # Mix voice tracks at exact timestamps over ducked ambient bed
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2", "-i", str(bed)]
    for _, w in wavs:
        cmd.extend(["-i", str(w)])

    f_parts = ["[0:a]volume=0.38[bed]"]
    mix_inputs = ["[bed]"]
    for idx, (ts, _) in enumerate(wavs, 1):
        ms = int(round(ts * 1000))
        f_parts.append(f"[{idx}:a]adelay={ms}|{ms},volume=1.18[v{idx}]")
        mix_inputs.append(f"[v{idx}]")

    f_parts.append(
        "".join(mix_inputs)
        + f"amix=inputs={len(mix_inputs)}:duration=first:normalize=0,"
        + "atrim=0:30.0,asetpts=PTS-STARTPTS,"
        + "loudnorm=I=-16.0:TP=-1.5:LRA=9,alimiter=limit=0.88[aout]"
    )

    mix_wav = work / "master_mix.wav"
    cmd.extend([
        "-filter_complex", ";".join(f_parts),
        "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(mix_wav),
    ])
    run(cmd)
    return mix_wav


def write_captions(stem_path: Path) -> None:
    cues = [
        ("00:00:00,500", "00:00:05,400", "Across seven states, forty million people\nrely on water stored behind Hoover Dam."),
        ("00:00:06,400", "00:00:11,600", "Diving through five real elevation grids reveals\nthe bleached mineral ring around Boulder Basin."),
        ("00:00:12,400", "00:00:18,700", "Compare July 2000 with July 2022: capacity fell\nto 27 percent, its lowest since April 1937."),
        ("00:00:19,500", "00:00:25,300", "In NASA's annual Landsat timelapse, the Overton Arm\nnarrows and dry sediment deltas advance year by year."),
        ("00:00:26,000", "00:00:29,600", "Every ridge and capture date comes straight\nfrom public geographic records."),
    ]
    srt = []
    vtt = ["WEBVTT", ""]
    for i, (a, b, txt) in enumerate(cues, 1):
        srt.append(f"{i}\n{a} --> {b}\n{txt}\n")
        vtt.append(f"{i}\n{a.replace(',', '.')} --> {b.replace(',', '.')}\n{txt}\n")
    stem_path.with_suffix(".en.srt").write_text("\n".join(srt), encoding="utf-8")
    stem_path.with_suffix(".en.vtt").write_text("\n".join(vtt), encoding="utf-8")


def main() -> int:
    FILMS_DIR.mkdir(parents=True, exist_ok=True)
    WORK_RENDER.mkdir(parents=True, exist_ok=True)
    overlays_dir = WORK_RENDER / "overlays"

    print("1/6 Generating anti-aliased RGBA broadcast lower-third overlays...")
    subprocess.run(["/usr/bin/python3", str(GEO_ROOT / "src/make_overlays.py"), str(overlays_dir)], check=True)

    print("2/6 Compiling C 3D USGS DEM perspective renderer...")
    bin_path = WORK_RENDER / "render_dem_flyin"
    run(["clang", "-O3", str(GEO_ROOT / "src/render_dem_flyin.c"), "-lm", "-o", str(bin_path)])

    # Decode 5 Lake Mead NAIP textures to compact 512x512 RGB24
    dem_args: list[str] = []
    for lvl in range(5):
        rgb_path = WORK_RENDER / f"naip_{lvl}.rgb"
        run([
            "ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "1",
            "-i", str(ASSETS_DIR / "textures" / f"photo-lake-{lvl}.jpg"),
            "-vf", "scale=512:512", "-f", "rawvideo", "-pix_fmt", "rgb24", str(rgb_path),
        ])
        dem_args.extend([str(ASSETS_DIR / "terrain" / f"dem-lake-{lvl}.bin"), str(rgb_path)])

    print("3/6 Rendering 12.0s real 3D USGS 3DEP DEM + NAIP fly-in (360 frames @ 1080p)...")
    seg1 = WORK_RENDER / "seg1_flyin.mp4"
    p_ren1 = subprocess.Popen([str(bin_path), "flyin", "360", *dem_args], stdout=subprocess.PIPE)
    p_ff1 = subprocess.Popen([
        "nice", "-n", "12", "ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "30", "-i", "pipe:0",
        "-i", str(overlays_dir / "lt_1a.png"),
        "-i", str(overlays_dir / "lt_1b.png"),
        "-filter_complex",
        "[0:v][1:v]overlay=0:0:enable='between(t,0.3,6.1)'[v1];"
        "[v1][2:v]overlay=0:0:enable='between(t,6.2,11.8)',format=yuv420p[vout]",
        "-map", "[vout]", "-c:v", "libx264", "-preset", "fast", "-crf", "19",
        "-r", "30", "-frames:v", "360", str(seg1),
    ], stdin=p_ren1.stdout)
    assert p_ren1.stdout is not None
    p_ren1.stdout.close()
    rc1 = p_ff1.wait()
    rc_r1 = p_ren1.wait()
    if rc1 != 0 or rc_r1 != 0:
        raise RuntimeError(f"seg1 failed: render={rc_r1}, ffmpeg={rc1}")

    print("4/6 Rendering 7.0s NASA Landsat 2000->2022 wipe + 6.67s NASA SVS mead.mp4 + 4.33s 3D hold...")
    seg2 = WORK_RENDER / "seg2_nasa_wipe.mp4"
    run([
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2",
        "-loop", "1", "-t", "5.0", "-r", "30", "-i", str(ASSETS_DIR / "nasa/lakemead_2000.jpg"),
        "-loop", "1", "-t", "5.0", "-r", "30", "-i", str(ASSETS_DIR / "nasa/lakemead_2022.jpg"),
        "-i", str(overlays_dir / "lt_2.png"),
        "-filter_complex",
        "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,fps=30,format=yuv420p[a];"
        "[1:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,fps=30,format=yuv420p[b];"
        "[a][b]xfade=transition=wipeleft:duration=3.0:offset=2.0[w];"
        "[w][2:v]overlay=0:0:enable='between(t,0.25,6.8)',format=yuv420p[vout]",
        "-map", "[vout]", "-c:v", "libx264", "-preset", "fast", "-crf", "19",
        "-r", "30", "-frames:v", "210", str(seg2),
    ])

    seg3 = WORK_RENDER / "seg3_mead_svs.mp4"
    run([
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2",
        "-i", str(SRC_DIR / "mead.mp4"),
        "-i", str(overlays_dir / "lt_3.png"),
        "-filter_complex",
        "[0:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[m];"
        "[m][1:v]overlay=0:0:enable='between(t,0.2,6.5)',format=yuv420p[vout]",
        "-map", "[vout]", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "19",
        "-r", "30", "-frames:v", "200", str(seg3),
    ])

    seg4 = WORK_RENDER / "seg4_hold.mp4"
    p_ren4 = subprocess.Popen([str(bin_path), "hold", "130", *dem_args], stdout=subprocess.PIPE)
    p_ff4 = subprocess.Popen([
        "nice", "-n", "12", "ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "30", "-i", "pipe:0",
        "-i", str(overlays_dir / "lt_4.png"),
        "-filter_complex",
        "[0:v][1:v]overlay=0:0:enable='between(t,0.2,4.1)',fade=t=out:st=3.6:d=0.73,format=yuv420p[vout]",
        "-map", "[vout]", "-c:v", "libx264", "-preset", "fast", "-crf", "19",
        "-r", "30", "-frames:v", "130", str(seg4),
    ], stdin=p_ren4.stdout)
    assert p_ren4.stdout is not None
    p_ren4.stdout.close()
    rc4 = p_ff4.wait()
    rc_r4 = p_ren4.wait()
    if rc4 != 0 or rc_r4 != 0:
        raise RuntimeError(f"seg4 failed: render={rc_r4}, ffmpeg={rc4}")

    print("5/6 Synthesizing timed narration + ambient stereo soundtrack...")
    mix_wav = build_voice_track(WORK_RENDER)

    print("6/6 Mastering BT.709 faststart 1080p proof MP4 + SRT/VTT captions...")
    concat_txt = WORK_RENDER / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p}'" for p in (seg1, seg2, seg3, seg4)) + "\n",
        encoding="utf-8",
    )

    out_mp4 = FILMS_DIR / "Lake-Mead-Map-to-Ground.mp4"
    run([
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "2",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-i", str(mix_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-bf", "0",
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level:v", "4.1",
        "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-r", "30", "-video_track_timescale", "30000",
        "-af", "atrim=0:29.978,asetpts=PTS-STARTPTS",
        "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-t", "30.000",
        "-movflags", "+faststart", "-use_editlist", "0",
        str(out_mp4),
    ])

    write_captions(out_mp4)

    # Clean up temporary intermediate render files to save disk space
    shutil.rmtree(WORK_RENDER, ignore_errors=True)

    print(f"Mastered: {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")

    # Validate with publish/src/check.py (full frame decode, A/V sync, BT.709, faststart, loudness, SRT!)
    if PUBLISH_CHECK.exists():
        print("Running full publish/src/check.py QA verification...")
        subprocess.run(
            ["/opt/homebrew/bin/python3", str(PUBLISH_CHECK), str(out_mp4)],
            cwd=str(GEO_ROOT),
            check=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
