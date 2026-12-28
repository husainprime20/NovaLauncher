"""Command line entry point: `python -m imagetool ...`."""

import argparse
import json
import os
import sys

from .container import build_dynamic_vhd, build_sparse, open_image
from .ext4 import Ext4
from .session import Session


def human(n):
    value = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def cmd_info(args):
    with open_image(args.image) as img:
        fs = Ext4(img)
        stats = fs.stats()
        print(f"{args.image}")
        print(f"  container   {img.kind}")
        print(f"  volume      {human(stats.total)} total, {human(stats.free)} free "
              f"({stats.total - stats.free} used)")
        print(f"  inodes      {stats.inodes - stats.free_inodes} of {stats.inodes} used")
        print(f"  block size  {stats.block_size}")
        print(f"  features    {', '.join(stats.features)}")
        if stats.label:
            print(f"  label       {stats.label}")


def cmd_ls(args):
    with open_image(args.image) as img:
        fs = Ext4(img)
        for entry in fs.list_dir(fs.resolve(args.path)):
            marker = "d" if entry["type"] == "dir" else "-"
            try:
                size = fs.stat(args.path.rstrip("/") + "/" + entry["name"])["size"]
            except Exception:
                size = 0
            print(f"{marker} {size:>12}  {entry['name']}")


def cmd_cat(args):
    with open_image(args.image) as img:
        fs = Ext4(img)
        data = fs.read_file(fs.resolve(args.path), limit=args.limit)
        sys.stdout.write(data.decode("utf-8", "replace"))


def cmd_scan(args):
    session = Session()
    session.open(args.image, writable=False)
    result = session.scan()
    print(f"reclaimable: {human(result['total'])}")
    for item in result["items"]:
        if args.category and item["category"] != args.category:
            continue
        print(f"  [{item['risk']:<7}] {human(item['size']):>10}  {item['key']}")
    session.close()


def cmd_debloat(args):
    session = Session()
    session.open(args.image, writable=not args.dry_run)
    result = session.scan()
    allowed = set(args.risk.split(","))
    paths = [item["key"] for item in result["items"] if item["risk"] in allowed]
    if args.category:
        wanted = set(args.category.split(","))
        paths = [p for p in paths if any(i["key"] == p and i["category"] in wanted
                                        for i in result["items"])]
    if not paths:
        print("nothing to remove")
        return
    print(("would remove" if args.dry_run else "removing") + f" {len(paths)} item(s):")
    for path in paths:
        print("  " + path)
    if args.dry_run:
        session.close()
        return
    applied = session.apply(paths, make_backup=True)
    print(f"removed {len(applied['removed'])} · freed {human(applied['freed_bytes'])}"
          f" · backup {session.backup_path}")
    for error in applied["errors"]:
        print("  error: " + error)
    session.close()


def cmd_rm(args):
    session = Session()
    session.open(args.image, writable=True)
    applied = session.apply(args.paths, make_backup=True)
    print(f"removed {len(applied['removed'])} · freed {human(applied['freed_bytes'])}")
    for error in applied["errors"]:
        print("  error: " + error)
    session.close()


def cmd_write(args):
    content = open(args.content, "rb").read() if args.content else sys.stdin.buffer.read()
    session = Session()
    session.open(args.image, writable=True)
    session.write_text(args.path, content.decode("utf-8", "replace"))
    print("written", args.path)
    session.close()


def cmd_convert(args):
    if args.format == "sparse":
        build_sparse(args.image, args.out)
    elif args.format == "vhd":
        build_dynamic_vhd(args.image, args.out)
    else:
        raise SystemExit("format must be sparse or vhd")
    print("wrote", args.out, human(os.path.getsize(args.out)))


def cmd_serve(args):
    from .server import serve
    serve(host=args.host, port=args.port, writable=not args.read_only, initial=args.image)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="imagetool",
        description="Open, inspect and debloat Android disk images (raw/sparse ext4, VHD).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("info", help="show filesystem geometry")
    p.add_argument("image")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("ls", help="list a directory")
    p.add_argument("image")
    p.add_argument("path", nargs="?", default="/")
    p.set_defaults(func=cmd_ls)

    p = sub.add_parser("cat", help="print a file")
    p.add_argument("image")
    p.add_argument("path")
    p.add_argument("--limit", type=int, default=1 << 20)
    p.set_defaults(func=cmd_cat)

    p = sub.add_parser("scan", help="list bloat candidates found on the image")
    p.add_argument("image")
    p.add_argument("--category")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("debloat", help="remove bloat (dry-run unless --apply)")
    p.add_argument("image")
    p.add_argument("--risk", default="safe")
    p.add_argument("--category")
    p.add_argument("--dry-run", action="store_true", default=False)
    p.add_argument("--apply", dest="dry_run", action="store_false")
    p.set_defaults(func=cmd_debloat)

    p = sub.add_parser("rm", help="delete paths from the image")
    p.add_argument("image")
    p.add_argument("paths", nargs="+")
    p.set_defaults(func=cmd_rm)

    p = sub.add_parser("write", help="rewrite a file in place")
    p.add_argument("image")
    p.add_argument("path")
    p.add_argument("--content", help="file whose bytes are written")
    p.set_defaults(func=cmd_write)

    p = sub.add_parser("convert", help="wrap a raw image as sparse or VHD")
    p.add_argument("image")
    p.add_argument("out")
    p.add_argument("--format", default="sparse", choices=["sparse", "vhd"])
    p.set_defaults(func=cmd_convert)

    p = sub.add_parser("serve", help="run the browser UI")
    p.add_argument("image", nargs="?")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=7860)
    p.add_argument("--write", dest="read_only", action="store_false", default=False)
    p.add_argument("--read-only", dest="read_only", action="store_true")
    p.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
