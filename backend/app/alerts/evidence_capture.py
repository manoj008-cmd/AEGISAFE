"""Automatic evidence snapshot and video clip capture for validated incidents."""

from pathlib import Path
from typing import Optional, Tuple

import av
import cv2

from app.detection.pipeline import DetectionPipeline
from app.video.source_manager import VideoSourceManager

BACKEND_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_IMAGES_DIR = BACKEND_ROOT / "evidence" / "images"
EVIDENCE_VIDEOS_DIR = BACKEND_ROOT / "evidence" / "videos"


def capture_evidence(
    stem: str,
    source_manager: VideoSourceManager,
    person_pipeline: Optional[DetectionPipeline] = None,
    max_clip_frames: int = 30,
) -> Tuple[Optional[str], Optional[str]]:
    """Save a JPEG snapshot and MP4 clip from the active frame buffer."""
    EVIDENCE_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_VIDEOS_DIR.mkdir(parents=True, exist_ok=True)

    snapshot_filename: Optional[str] = None
    video_filename: Optional[str] = None

    jpeg_bytes: Optional[bytes] = None
    if person_pipeline is not None and person_pipeline.enabled:
        jpeg_bytes = person_pipeline.get_latest_annotated_jpeg()
    if jpeg_bytes is None:
        jpeg_bytes = source_manager.buffer.get_latest_jpeg(quality=85)

    if jpeg_bytes is not None:
        snap_name = f"{stem}.jpg"
        snap_path = EVIDENCE_IMAGES_DIR / snap_name
        snap_path.write_bytes(jpeg_bytes)
        snapshot_filename = snap_name

    entries = source_manager.buffer.get_recent(max_clip_frames)
    if entries:
        first = entries[0]
        # Ensure even dimensions for YUV420p H.264 browser compatibility.
        width = first.width - (first.width % 2)
        height = first.height - (first.height % 2)
        status = source_manager.get_status()
        raw_fps = float(status.get("fps") or status.get("source_fps") or 15.0)
        fps = max(8, min(int(round(raw_fps)), 30))

        vid_name = f"{stem}.mp4"
        vid_path = EVIDENCE_VIDEOS_DIR / vid_name
        encoded_ok = False

        try:
            with av.open(
                str(vid_path),
                mode="w",
                options={"movflags": "faststart"},
            ) as container:
                stream = container.add_stream("libx264", rate=fps)
                stream.width = width
                stream.height = height
                stream.pix_fmt = "yuv420p"
                stream.options = {"preset": "ultrafast"}
                for entry in entries:
                    frame = entry.frame
                    if entry.width != width or entry.height != height:
                        frame = cv2.resize(frame, (width, height))
                    av_frame = av.VideoFrame.from_ndarray(frame, format="bgr24")
                    for packet in stream.encode(av_frame):
                        container.mux(packet)
                for packet in stream.encode():
                    container.mux(packet)
            encoded_ok = vid_path.exists() and vid_path.stat().st_size > 0
        except Exception:
            encoded_ok = False

        if not encoded_ok:
            writer = cv2.VideoWriter(
                str(vid_path),
                cv2.VideoWriter_fourcc(*"mp4v"),
                float(fps),
                (width, height),
            )
            if writer.isOpened():
                try:
                    for entry in entries:
                        frame = entry.frame
                        if entry.width != width or entry.height != height:
                            frame = cv2.resize(frame, (width, height))
                        writer.write(frame)
                finally:
                    writer.release()

        if vid_path.exists() and vid_path.stat().st_size > 0:
            video_filename = vid_name
        else:
            vid_path.unlink(missing_ok=True)

    return snapshot_filename, video_filename


def delete_evidence_files(
    snapshot_filename: Optional[str],
    video_filename: Optional[str],
) -> None:
    """Remove stored snapshot and video clip files for a deleted incident."""
    if snapshot_filename:
        target = (EVIDENCE_IMAGES_DIR / Path(snapshot_filename).name).resolve()
        if EVIDENCE_IMAGES_DIR.resolve() in target.parents:
            target.unlink(missing_ok=True)
    if video_filename:
        target = (EVIDENCE_VIDEOS_DIR / Path(video_filename).name).resolve()
        if EVIDENCE_VIDEOS_DIR.resolve() in target.parents:
            target.unlink(missing_ok=True)
