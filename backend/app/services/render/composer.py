"""Motor de edición automática con FFmpeg → MP4 1080x1920, 30 fps, H.264 + AAC."""
import random
from dataclasses import dataclass
from pathlib import Path

from app.services import ffmpeg_utils as ff
from app.services.render import graphics
from app.services.render.styles import font
from app.services.render.subtitles import build_ass

FPS = 30
W, H = 1080, 1920


@dataclass
class Scene:
    start: float
    end: float
    kind: str           # photo | video | ai_image | graphic
    path: str
    is_ai: bool = False
    on_screen_text: str = ""
    emphasis_words: list | None = None
    show_banner: bool = True


def _motion_expr(motion: str, frames: int, strength: float) -> tuple[str, str, str]:
    z_end = 1 + strength
    inc = strength / max(1, frames)
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if motion == "zoom_in":
        return f"min(zoom+{inc:.6f},{z_end})", cx, cy
    if motion == "zoom_in_fast":
        return f"min(zoom+{inc * 1.6:.6f},{z_end + 0.1})", cx, cy
    if motion == "zoom_out":
        return f"if(eq(on,0),{z_end},max(zoom-{inc:.6f},1))", cx, cy
    zf = f"{1 + strength * 0.8:.3f}"
    if motion == "pan_left":
        return zf, f"(iw-iw/zoom)*(1-on/{frames})", cy
    if motion == "pan_right":
        return zf, f"(iw-iw/zoom)*on/{frames}", cy
    if motion == "pan_up":
        return zf, cx, f"(ih-ih/zoom)*(1-on/{frames})"
    return f"min(zoom+{inc:.6f},{z_end})", cx, cy


def render_scene_clip(scene: Scene, length: float, idx: int, style: dict, workdir: Path) -> str:
    out = workdir / f"scene_{idx:02d}.mp4"
    frames = max(2, int(round(length * FPS)))
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]
    if scene.kind == "video":
        grade = {"contrast": ",eq=contrast=1.08:saturation=1.1", "warm": ",colorbalance=rs=.05:bs=-.05",
                 "cool": ",colorbalance=rs=-.04:bs=.05"}.get(style["grade"], "")
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}"
              f",zoompan=z='min(zoom+0.0006,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}{grade}")
        ff.run(["-stream_loop", "-1", "-i", scene.path, "-t", f"{length:.3f}", "-vf", vf, *enc, str(out)])
    else:
        prepared = workdir / f"scene_{idx:02d}_canvas.jpg"
        if scene.kind == "graphic":
            prepared = Path(scene.path)
        else:
            graphics.compose_vertical(scene.path, str(prepared), style["fill_mode"], style["grade"])
        motion = style["motions"][idx % len(style["motions"])]
        z, x, y = _motion_expr(motion, frames, style["zoom_strength"] if scene.kind != "graphic" else 0.06)
        vf = (f"scale={int(W * graphics.WORK_SCALE * 2)}:-2,zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},"
              f"setsar=1,format=yuv420p")
        ff.run(["-i", str(prepared), "-vf", vf, "-frames:v", str(frames), *enc, str(out)])
    return str(out)


def make_whoosh(dest: Path) -> str:
    ff.run(["-f", "lavfi", "-i", "anoisesrc=d=0.6:c=pink:a=0.6", "-af",
            "highpass=f=300,lowpass=f=5000,afade=t=in:d=0.25,afade=t=out:st=0.25:d=0.35,volume=0.35",
            "-ar", "48000", "-ac", "2", str(dest)])
    return str(dest)


def compose(scenes: list[Scene], words: list[dict], voice_path: str, style: dict, workdir: Path, out_path: str,
            music_path: str | None = None, music_db: int = -20, sfx: bool = True, credits: str = "") -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    total = scenes[-1].end
    T = style["transition_duration"]
    rng = random.Random(style["seed"])
    clips, lengths = [], []
    for i, sc in enumerate(scenes):
        length = (sc.end - sc.start) + (T if i < len(scenes) - 1 else 0)
        lengths.append(length)
        clips.append(render_scene_clip(sc, length, i, style, workdir))

    sub_family, _ = font(style["sub_font"])
    title_family, _ = font(style["title_font"])
    ai_ranges = [(s.start, s.end) for s in scenes if s.is_ai]
    seg_dicts = [dict(start=s.start, end=s.end, on_screen_text=s.on_screen_text, emphasis_words=s.emphasis_words or [],
                      show_banner=s.show_banner) for s in scenes]
    ass = build_ass(words, seg_dicts, style, sub_family, title_family, ai_ranges, credits, total)
    ass_path = workdir / "subs.ass"
    ass_path.write_text(ass, encoding="utf-8")

    inputs = []
    for c in clips:
        inputs += ["-i", c]
    n = len(clips)
    inputs += ["-i", voice_path]
    voice_idx = n
    next_idx = n + 1
    music_idx = sfx_idx = None
    if music_path:
        inputs += ["-stream_loop", "-1", "-i", music_path]
        music_idx = next_idx
        next_idx += 1
    if sfx and n > 1:
        inputs += ["-i", make_whoosh(workdir / "whoosh.wav")]
        sfx_idx = next_idx

    fc = []
    prev, acc_len, offsets = "[0:v]", lengths[0], []
    for i in range(1, n):
        trans = style["transitions"][(i - 1) % len(style["transitions"])]
        off = acc_len - T
        offsets.append(off)
        lbl = f"[x{i}]"
        fc.append(f"{prev}[{i}:v]xfade=transition={trans}:duration={T}:offset={off:.3f}{lbl}")
        prev, acc_len = lbl, acc_len + lengths[i] - T
    fontsdir = str(Path(font(style["sub_font"])[1]).parent).replace(":", r"\:")
    vchain = f"{prev}ass='{str(ass_path)}':fontsdir='{fontsdir}'"
    if style.get("progress_bar"):
        color = style["highlight"].lstrip("#")
        vchain += f",drawbox=x=0:y=0:w='iw*t/{total:.3f}':h=12:color=0x{color}@0.95:t=fill"
    vchain += ",format=yuv420p[vout]"
    fc.append(vchain)

    # audio: voz + música con ducking + whooshes en transiciones + normalización a -14 LUFS (estándar YouTube)
    fc.append(f"[{voice_idx}:a]aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur=1.5,atrim=0:{total:.3f},asplit=2[voice][vsc]")
    mix = ["[voice]"]
    if music_idx is not None:
        fc.append(f"[{music_idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.3f},volume={music_db}dB,"
                  f"afade=t=in:d=0.8,afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[mus]")
        fc.append("[mus][vsc]sidechaincompress=threshold=0.04:ratio=6:attack=15:release=350[duck]")
        mix.append("[duck]")
    else:
        fc.append("[vsc]anullsink")
    if sfx_idx is not None and offsets:
        k = len(offsets)
        fc.append(f"[{sfx_idx}:a]asplit={k}" + "".join(f"[w{j}]" for j in range(k)))
        for j, off in enumerate(offsets):
            d = int(max(0, off - 0.15) * 1000)
            fc.append(f"[w{j}]adelay={d}|{d}[wd{j}]")
            mix.append(f"[wd{j}]")
    fc.append("".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11,"
              f"atrim=0:{total:.3f}[aout]")

    ff.run([*inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-profile:v", "high", "-level", "4.2", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{total:.3f}", out_path],
           timeout=1800)
    _ = rng
    return {"duration": total, "scenes": n, "ass": str(ass_path)}


def thumbnail(video_path: str, dest: str, at: float = 1.2) -> str:
    ff.run(["-ss", f"{at}", "-i", video_path, "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "3", dest])
    return dest
