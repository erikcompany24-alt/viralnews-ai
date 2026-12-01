"""El material de stock con fondo de croma (pantalla verde) no debe colarse en los vídeos."""
from PIL import Image

from app.services.media import finder, providers as P


def test_green_screen_photo_rejected(tmp_path):
    img = Image.new("RGB", (540, 960), (20, 200, 40))
    img.paste((150, 120, 90), (200, 300, 340, 800))  # figurita en el centro
    p = tmp_path / "g.jpg"; img.save(p)
    assert finder.looks_like_chroma(str(p), "photo")


def test_normal_photo_accepted(tmp_path):
    img = Image.new("RGB", (540, 960), (90, 110, 130))
    img.paste((60, 140, 60), (0, 700, 540, 960))  # césped natural abajo
    p = tmp_path / "n.jpg"; img.save(p)
    assert not finder.looks_like_chroma(str(p), "photo")


def test_green_screen_video_rejected(tmp_path):
    import subprocess
    p = tmp_path / "g.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x14C828:s=540x960:d=3", "-pix_fmt", "yuv420p", str(p)], check=True)
    assert finder.looks_like_chroma(str(p), "video")


def test_tags_filter():
    c = P.Candidate("video", "pixabay", "1", "u", "s", "l", "lu", tags="man, dancing, green screen")
    assert finder._bad_tags(c)
    assert not finder._bad_tags(P.Candidate("photo", "pexels", "2", "u", "https://www.pexels.com/photo/actor-on-stage-123/", "l", "lu"))
