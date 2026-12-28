# Armora Image Tool

A small, honest replacement for "BSI CUSTOMIZER"-style image editors: point it at an
Android system image (`.img`, `.vhd`, sparse image or ISO) and browse the real
filesystem tree, delete bloat, and edit text files such as `build.prop` or `hosts`
— with the filesystem checksums and free-space counters rebuilt correctly, so the
image still boots.

Everything is Python standard library. No pip install, no Windows drivers, no
kernel mounts. It runs on Windows, macOS and Linux.

```
tools/imagetool
├── imagetool/
│   ├── container.py   raw / Android sparse / fixed+dynamic VHD / partition slice
│   ├── ext4.py        ext4 read + write (extents, dirs, checksums, bitmaps)
│   ├── iso9660.py     read-only ISO9660 + Joliet browser
│   ├── debloat.py     curated bloat rules with risk levels
│   ├── session.py     one open image + backups + operation log
│   ├── server.py      local HTTP API
│   ├── ui.py          the single-page interface
│   └── __main__.py    the CLI
└── tests/selftest.py  builds throwaway images and validates them with e2fsck
```

## Quick start on Windows (BlueStacks)

1. Install Python 3.9 or newer from python.org (tick "Add python.exe to PATH").
2. **Close BlueStacks completely.** An image that is in use must not be edited.
3. Double-click `START-WINDOWS.cmd`, or run:

   ```bat
   cd tools\imagetool
   py -3 -m imagetool serve --write
   ```

4. Your browser opens `http://127.0.0.1:7860`. Paste the image path, for example:

   ```
   C:\ProgramData\BlueStacks_nxt\Engine\Pie64\Root.vhd
   C:\ProgramData\BlueStacks_msi5\Engine\Pie64\Root.vhd
   D:\images\system.img
   ```

5. Open → browse the tree, tick bloat items, press **Apply**, or select a file to
   inspect and edit it. The first change writes `Root.vhd.bak-<timestamp>` next to
   the image; copy that back to undo everything.

The tool shows what it changed in the activity log. `--write` is required for any
mutation: `py -3 -m imagetool serve` alone gives you a read-only browser.

## Command line

```bat
py -3 -m imagetool info    Root.vhd            :: geometry, free space, features
py -3 -m imagetool ls      Root.vhd /system/app
py -3 -m imagetool cat     Root.vhd /system/build.prop
py -3 -m imagetool scan    Root.vhd --category google
py -3 -m imagetool debloat Root.vhd --dry-run  :: show what would go
py -3 -m imagetool debloat Root.vhd --apply --risk safe
py -3 -m imagetool rm      Root.vhd /system/app/Chrome /product/app/YouTube
py -3 -m imagetool write   Root.vhd /system/etc/hosts --content hosts.txt
py -3 -m imagetool convert Root.vhd system.sparse.img --format sparse
py -3 -m imagetool serve   Root.vhd --write --port 7860
```

`debloat` defaults to `--dry-run`; nothing is removed until you pass `--apply`.

## What it can do

* **Browse** any ext4 image like a file manager: folders, sizes, files, breadcrumbs.
* **Debloat** with a rule list split into *telemetry / Google / AOSP / core*. Every
  candidate carries a risk level (`safe`, `caution`, `risky`) and a one-line reason,
  and the core-system entries are never applied without an explicit confirmation.
* **Rewrite text files in place** — `build.prop`, `hosts`, scripts, `.xml` configs.
  The new content must fit the blocks the file already owns; that is what keeps the
  filesystem valid without any allocator work.
* **Delete files and whole directory trees**, recursively, with inode/block bitmaps,
  group counters, superblock counters, directory link counts and all metadata
  checksums updated.
* **Backups** are written next to the image before the first modification, and every
  action is logged in the UI.
* **ISO9660/Joliet** images open read-only for browsing and extraction.
* Container handling covers **raw `.img`**, **Android sparse `.img`**
  (`simg2img` output), **fixed and dynamic VHD**, and plain disk images where the
  ext4 partition sits at an offset (MBR or GPT table is found automatically).

## What it deliberately does not do

Being straight with you about the boundaries, because a tool that lies about this
produces images that do not boot:

* **Only ext4.** Android `system.img` files are ext4 in the vast majority of builds,
  but older/odd ones are `erofs`, `f2fs`, `cramfs` or a raw `yaffs`. Those are
  detected and refused with a message instead of being damaged. BlueStacks `Root.vhd`
  is ext4.
* **No APK repacking.** Deleting `.apk` files and editing text is supported; changing
  what is *inside* an APK is a different tool.
* **In-place edits only.** Growing a file needs block allocation; the tool says so
  and refuses instead of corrupting the volume. Shrinking is fine.
* **No partition-table surgery.** It edits filesystems inside partitions, it does not
  move or resize partitions.
* **VHDX is not supported.** Convert first:
  `qemu-img convert -f vhdx -O vpc in.vhdx out.vhd`.
* **Close the emulator first.** Editing a mounted image gives the guest a stale view
  of a filesystem it thinks it owns. The tool cannot detect that from the outside.
* **The journal is not rewritten.** Images that were shut down cleanly (which is what
  a stopped BlueStacks leaves behind) have an empty journal, so this is safe. If you
  pulled an image from a running device, run a read-only `e2fsck -fn` on it first.

## Verifying it

```bash
cd tools/imagetool
python3 tests/selftest.py
```

The self-test builds a 128 MiB ext4 image, creates and deletes directories, rewrites
a file, and then runs `e2fsck -fn` — the check fails if e2fsck reports anything at
all. It also round-trips a sparse image, a dynamic VHD, an MBR-partitioned disk and
an ISO9660 image. CI runs the same test on every push that touches the tool.

## Safety checklist

1. Copy `Root.vhd` somewhere safe before the first session.
2. Keep BlueStacks closed while editing.
3. Make one change, boot, confirm — then make the next.
4. If BlueStacks refuses to start, restore the `.bak-<timestamp>` file.

That last step is the whole reason the backup is automatic.
