import json
import re
import subprocess


class FFmpegError(Exception):
    pass


def run(args: list[str], timeout: int = 900) -> str:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-y", *args], capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise FFmpegError(p.stderr[-3000:])
    return p.stderr


def probe(path: str) -> dict:
    p = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                       capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise FFmpegError(p.stderr)
    return json.loads(p.stdout)


def duration(path: str) -> float:
    return float(probe(path)["format"]["duration"])


def analyze(path: str, filters: str, audio: bool = False) -> str:
    """Ejecuta filtros de análisis (blackdetect, silencedetect, ebur128) y devuelve el log."""
    args = ["-hide_banner", "-nostats", "-i", path]
    args += (["-af", filters, "-vn"] if audio else ["-vf", filters, "-an"])
    args += ["-f", "null", "-"]
    p = subprocess.run(["ffmpeg", *args], capture_output=True, text=True, timeout=900)
    return p.stderr


def silences(path: str, noise_db: int = -40, min_d: float = 0.25) -> list[tuple[float, float]]:
    log = analyze(path, f"silencedetect=noise={noise_db}dB:d={min_d}", audio=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    return list(zip(starts, ends + [None] * (len(starts) - len(ends))))
