#!/usr/bin/env python3
"""
Resume-safe single-process Blender frame renderer with periodic ZIP checkpoints.
Skips existing valid frame_####.png files so interrupted Colab/Kaggle sessions
resume seamlessly without reloading the .blend scene per frame.

Usage:
  blender -b /content/flight_1549.blend --python render_frames_resume.py -- \
    --frames-dir /content/frames \
    --start 1 --end 1890 \
    --checkpoint-every 250 \
    --checkpoint-dir /content/checkpoints
"""

import argparse
import os
import sys
import time
import zipfile

import bpy


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser(description="Resume-safe Blender animation renderer")
    p.add_argument("--frames-dir", default="/content/frames")
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--end", type=int, default=0)
    p.add_argument("--checkpoint-every", type=int, default=250)
    p.add_argument("--checkpoint-dir", default="/content/checkpoints")
    p.add_argument("--step", type=int, default=1)
    return p.parse_args(argv)


def write_checkpoint(frames_dir, checkpoint_dir, up_to_frame):
    os.makedirs(checkpoint_dir, exist_ok=True)
    zip_path = os.path.join(checkpoint_dir, f"frames_chk_{up_to_frame:04d}.zip")
    files = sorted(f for f in os.listdir(frames_dir) if f.endswith(".png"))
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        for fn in files:
            zf.write(os.path.join(frames_dir, fn), arcname=fn)
    size_mb = os.path.getsize(zip_path) / (1024 * 1024)
    print(f"[Checkpoint] Saved {len(files)} frames -> {zip_path} ({size_mb:.1f} MB)", flush=True)


def main():
    args = parse_args()
    scene = bpy.context.scene
    os.makedirs(args.frames_dir, exist_ok=True)

    f_start = max(1, args.start)
    f_end = args.end if args.end > 0 else scene.frame_end
    total = f_end - f_start + 1

    print(
        f"[Render] Engine={scene.render.engine} | "
        f"Res={scene.render.resolution_x}x{scene.render.resolution_y} | "
        f"Frames={f_start}..{f_end} (step {args.step})",
        flush=True,
    )

    t_global = time.time()
    rendered_now = 0
    skipped = 0

    for idx, frame in enumerate(range(f_start, f_end + 1, args.step), start=1):
        out_path = os.path.join(args.frames_dir, f"frame_{frame:04d}.png")
        if os.path.exists(out_path) and os.path.getsize(out_path) > 4096:
            skipped += 1
            continue

        t0 = time.time()
        scene.frame_set(frame)
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        rendered_now += 1

        if frame == f_start or rendered_now == 1 or frame % 10 == 0 or frame == f_end:
            avg = (time.time() - t_global) / max(1, rendered_now)
            eta_min = (avg * (total - skipped - rendered_now)) / 60.0
            print(
                f"FRAME {frame}/{f_end}  {dt:.2f}s  "
                f"(done={rendered_now}, skipped={skipped}, eta~{eta_min:.1f}m)",
                flush=True,
            )

        if args.checkpoint_every > 0 and rendered_now > 0 and frame % args.checkpoint_every == 0:
            write_checkpoint(args.frames_dir, args.checkpoint_dir, frame)

    elapsed_min = (time.time() - t_global) / 60.0
    print(
        f"[Finished] rendered={rendered_now}, skipped={skipped}, elapsed={elapsed_min:.1f} min",
        flush=True,
    )


if __name__ == "__main__":
    main()
