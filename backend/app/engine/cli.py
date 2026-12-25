"""Standalone CLI for running Yash's CV + Physics engine on a video + geo JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from app.engine.analyzer import analyze_video
from app.engine.benchmarks import compute_benchmarks, compute_frontend_benchmarks


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vega-engine",
        description="Run Vega-Audit standalone CV + IRC/SSD Safe Speed engine.",
    )
    parser.add_argument("--video", type=Path, help="Path to input dashcam .mp4 file")
    parser.add_argument("--geo", type=Path, help="Path to sample geo_timeline JSON file")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("backend/storage/outputs"),
        help="Directory for annotated H.264 MP4 and snapshot JPEGs",
    )
    parser.add_argument("--job-id", default="cli_audit", help="Job ID prefix for output files")
    parser.add_argument("--wet", action="store_true", help="Force is_wet_or_low_vis=True")
    parser.add_argument(
        "--synthetic-gps",
        action="store_true",
        help="Force synthetic_gps_fallback=True and gps_source='interpolated'",
    )
    parser.add_argument("--no-video", action="store_true", help="Skip rendering annotated MP4")
    parser.add_argument("--telemetry-out", type=Path, help="Optional path to save output JSON")
    parser.add_argument(
        "--benchmarks",
        action="store_true",
        help="Print frontend-compatible Day/Night/Rain benchmark JSON array and exit",
    )
    parser.add_argument(
        "--benchmarks-detailed",
        action="store_true",
        help="Print detailed 4-condition benchmark wrapper JSON and exit",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.benchmarks_detailed:
        print(json.dumps(compute_benchmarks(), indent=2))
        return 0

    if args.benchmarks:
        print(json.dumps(compute_frontend_benchmarks(), indent=2))
        return 0

    if not args.video or not args.geo:
        parser.error("--video and --geo are required unless --benchmarks is set")

    geo_payload = json.loads(args.geo.read_text(encoding="utf-8"))
    result = analyze_video(
        video_path=args.video,
        geo_timeline=geo_payload,
        output_dir=args.output_dir,
        job_id=args.job_id,
        is_wet_or_low_vis=True if args.wet else None,
        synthetic_gps_fallback=True if args.synthetic_gps else None,
        render_video=not args.no_video,
    )

    payload = result.to_dict()
    if args.telemetry_out:
        args.telemetry_out.parent.mkdir(parents=True, exist_ok=True)
        args.telemetry_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    else:
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
