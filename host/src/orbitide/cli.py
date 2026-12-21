"""`orbitide` command-line entry point (Stage 1).

    orbitide devices
    orbitide routing-test --device "Orbitide Pair" --speaker A=1,2 --speaker B=3,4
"""

from __future__ import annotations

import argparse
import sys

from .channel_map import ChannelMapError, build_channel_map
from .routing_pattern import MAX_AMPLITUDE, build_routing_pattern


def cmd_devices(args: argparse.Namespace) -> int:
    from .audio_io import list_devices

    print(f"{'idx':>3}  {'out':>3}  {'in':>3}  {'default Hz':>10}  {'host API':<12}  name")
    for d in list_devices():
        if args.outputs_only and d["max_output_channels"] < 1:
            continue
        print(
            f"{d['index']:>3}  {d['max_output_channels']:>3}  {d['max_input_channels']:>3}  "
            f"{d['default_samplerate']:>10.0f}  {d['hostapi_name']:<12}  {d['name']}"
        )
    print("\n'out'/'in' = channel counts. Output channels are numbered 1..out, as in Audio MIDI Setup.")
    return 0


def cmd_routing_test(args: argparse.Namespace) -> int:
    from .audio_io import check_output, play_blocking, resolve_output_device

    # Validate the mapping syntax before touching hardware.
    cmap = build_channel_map(args.speaker)

    dev = resolve_output_device(args.device)
    sr = args.samplerate or int(dev.default_samplerate)
    print(f"device   : [{dev.index}] {dev.name} ({dev.hostapi})")
    print(f"channels : {dev.max_output_channels} output, opening all of them @ {sr} Hz")
    print(f"mapping  : {cmap.describe()}")

    cmap.validate_against(dev.max_output_channels)
    check_output(dev, dev.max_output_channels, sr)

    pattern = build_routing_pattern(
        cmap, dev.max_output_channels, sr, amplitude=args.amplitude, beeps=args.beeps
    )
    for lb, hz in pattern.pitches_hz.items():
        print(f"pitch    : {lb} = {hz:.0f} Hz")
    print(f"duration : {len(pattern.buffer) / sr:.1f} s, amplitude {args.amplitude} "
          "(start low, raise system volume if needed)")
    print("\nPlaying:")
    for seg in pattern.segments:
        print(f"  {seg.start / sr:5.2f}s  {seg.name:<10}  -> {', '.join(seg.active)}")

    if args.dry_run:
        print("\n--dry-run: not playing.")
        return 0

    status = play_blocking(dev, pattern.buffer, sr)
    print(f"\ndone. stream status: {status or 'no underruns/overruns reported'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="orbitide", description="Orbitide host CLI (Stage 1).")
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("devices", help="list audio devices and channel counts")
    d.add_argument("--outputs-only", action="store_true", help="hide input-only devices")
    d.set_defaults(func=cmd_devices)

    r = sub.add_parser(
        "routing-test",
        help="play each speaker alone, then all together",
        description="Channels are numbered from 1, matching Audio MIDI Setup's Configure Speakers.",
    )
    r.add_argument("--device", required=True, help="device index or unique name substring")
    r.add_argument(
        "--speaker", action="append", required=True, metavar="LABEL=CH[,CH]",
        help="map a speaker to 1-based channel(s); repeat per speaker, e.g. A=1,2 B=3,4",
    )
    r.add_argument("--samplerate", type=int, help="default: the device's default rate")
    r.add_argument("--amplitude", type=float, default=0.1,
                   help=f"peak level 0..{MAX_AMPLITUDE} (default 0.1 = -20 dBFS)")
    r.add_argument("--beeps", type=int, default=3, help="beeps per segment (default 3)")
    r.add_argument("--dry-run", action="store_true", help="validate and print plan, don't play")
    r.set_defaults(func=cmd_routing_test)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from .audio_io import DeviceError

    try:
        return args.func(args)
    except (ChannelMapError, DeviceError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
