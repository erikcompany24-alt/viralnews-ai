"""Almacenamiento de vídeos. Local por defecto; si S3_BUCKET está definido, copia también a S3/R2/B2/MinIO."""
from pathlib import Path

from app.config import get_settings


def s3_configured() -> bool:
    s = get_settings()
    return bool(s.s3_bucket and s.s3_access_key_id and s.s3_secret_access_key)


def upload_file(local_path: str, key: str) -> str | None:
    if not s3_configured():
        return None
    import boto3
    s = get_settings()
    c = boto3.client("s3", endpoint_url=s.s3_endpoint_url or None, aws_access_key_id=s.s3_access_key_id,
                     aws_secret_access_key=s.s3_secret_access_key, region_name=s.s3_region)
    c.upload_file(local_path, s.s3_bucket, key, ExtraArgs={"ContentType": "video/mp4" if key.endswith(".mp4") else "image/jpeg"})
    return f"s3://{s.s3_bucket}/{key}"


def video_dir(video_id: int) -> Path:
    d = get_settings().media_dir / "videos" / str(video_id)
    d.mkdir(parents=True, exist_ok=True)
    return d
