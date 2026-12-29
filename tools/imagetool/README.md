# Armora Image Tool

A native desktop app for opening Android/emulator disk images and actually changing
them: browse the real filesystem, delete bloat, add files, replace files, rename,
create folders, edit `build.prop`/`hosts`, extract, and convert between container
formats — with the ext4 metadata (bitmaps, counters, checksums) rebuilt correctly so
the image still boots.

It is not a web page and it does not need an emulator, a mount, or root. It reads and
writes the disk file directly.

```
tools/imagetool
├── start_gui.py            desktop app entry point (double-click / .exe)
├── imagetool/
│   ├── qtgui.py            the Qt desktop interface
│   ├── container.py        raw, Android sparse, VHD, VHDX, VDI, MBR/GPT slicing
│   ├── ext4.py             ext4 read + write (allocator, extents, dirs, checksums)
│   ├── iso9660.py          read-only ISO9660/Joliet browsing
│   ├── debloat.py          curated bloat rules with risk levels
│   ├── session.py          one open image, automatic backups, operation log
│   ├── server.py / ui.py   optional browser UI (same core, for phone/tablet)
│   └── __main__.py         command line tool
└── tests/                  self-test (e2fsck-verified) + headless GUI smoke test
```

## Getting it on Windows

**Option A — the .exe (no Python).** Download `ArmoraImageTool.exe` from the
[`imagetool-0.5` release](https://github.com/husainprime20/NovaLauncher/releases/tag/imagetool-0.5)
(or from the artifacts of any *Image tool → Windows executable* run). It is a
self-contained single file: double-click it. Windows shows "unknown publisher"
because the build is not code-signed — *More info → Run anyway*.

**Option B — from source.**

```
py -3 -m pip install PySide6-Essentials
cd tools\imagetool
py -3 start_gui.py
```

or double-click `START-WINDOWS.cmd`. The command line tool needs no extra packages at
all: `py -3 -m imagetool --help`.

## Why it never freezes

Every filesystem call runs on one serialised background worker, so the window keeps
painting while the disk is being read or written. Directory listings read one inode per
entry and **never** compute recursive folder sizes behind your back — that is what used
to make big `/system/app` trees feel stuck. Backups, debloat scans, conversions, saves
and permission changes all run in the background too, with a progress bar in the status
strip and a toast when they finish.

## What the app does

| Operation | How |
|---|---|
| Open | Toolbar **Open image…** — `.vhd`, `.vhdx`, `.vdi`, `.img` (raw or Android sparse), `.iso`, or a full disk image with an MBR/GPT table |
| Browse | Folder tree on the left, file table in the middle, preview on the right |
| Delete | Select rows → **Delete** (folders are recursive) |
| Add file | Select a folder → **Add file…** → pick a file on your PC |
| New folder | **New folder…** |
| Replace | Select a file → **Replace file…** (grows the file if needed) |
| Rename | **Rename…** or F2 |
| Edit text | `build.prop`, `hosts`, `.xml`, scripts: type in the preview and **Save in place** |
| Extract | **Extract…** writes the file to your PC |
| Debloat | **Debloat…** — grouped checklist with risk levels and reasons; apply in one go |
| Simplify index | Turns a hash-indexed folder into a plain one so files can be added there |
| Convert | **Export / convert…** → raw, sparse, VHD, VHDX or VDI |
| Search | **Search everywhere…** matches any path on the image |
| Permissions | **Permissions…** (Ctrl+P) — octal mode, e.g. `644` for APKs, `755` for scripts |
| Backup | **Backup** — or just let the first change do it automatically |

**What to customise, step by step:** see [CUSTOMIZE.md](CUSTOMIZE.md) — ad/telemetry
blocking, debloat, disabling an app without deleting it, installing a launcher as a
system app, `build.prop` tuning, fonts, ringtones, boot animation, privileged
permissions, and the honest list of things this tool cannot do.

Every change is logged in the Activity panel, and a `*.bak-<timestamp>` copy of the
image is written before the first modification.

## Command line (same engine)

```
py -3 -m imagetool info     Root.vhd
py -3 -m imagetool ls       Root.vhd /system/app
py -3 -m imagetool scan     Root.vhd
py -3 -m imagetool debloat  Root.vhd --apply --risk safe
py -3 -m imagetool add      Root.vhd /system/etc/my.conf my.conf
py -3 -m imagetool replace  Root.vhd /system/build.prop build.prop
py -3 -m imagetool mkdir    Root.vhd /system/etc/init.d
py -3 -m imagetool mv       Root.vhd /system/app/Chrome ChromeOld
py -3 -m imagetool extract  Root.vhd /system/build.prop build.prop
py -3 -m imagetool simplify Root.vhd /system/app
py -3 -m imagetool chmod    Root.vhd /system/etc/init.sh 755
py -3 -m imagetool convert  Root.vhd system.vhdx --format vhdx
py -3 -m imagetool gui      Root.vhd
```

## Formats

| Container | Read | Write | Notes |
|---|---|---|---|
| raw `.img` / `.bin` / `.raw` | ✅ | ✅ | the plain case |
| Android sparse `.img` | ✅ | ✅ | writes update existing chunks only |
| VHD fixed (type 2) | ✅ | ✅ | |
| VHD dynamic (type 3) | ✅ | ✅ | BlueStacks `Root.vhd` |
| VHDX (dynamic) | ✅ | ✅ | new payload blocks are allocated on demand |
| VHDX differencing / with log replay | ✗ | ✗ | refused with a `qemu-img` conversion hint |
| VDI (VirtualBox / BlueStacks 4) | ✅ | ✅ | fixed and dynamic |
| MBR / GPT disk images | ✅ | ✅ | the ext4 partition inside is found automatically |
| ISO9660 / Joliet `.iso` | ✅ | read-only | browse + extract |
| erofs, f2fs, cramfs, QCOW2, `.bstk` bundles | ✗ | ✗ | see below |

`.bstk` is a BlueStacks app bundle, not a disk image — the BlueStacks disks that this
tool edits are `Root.vhd` / `Data.vhd` (newer builds) or `.vdi` (older builds).

## Where the emulator keeps its disk

```
C:\ProgramData\BlueStacks_nxt\Engine\Pie64\Root.vhd
C:\ProgramData\BlueStacks_msi5\Engine\Pie64\Root.vhd
C:\ProgramData\BlueStacks\Engine\Root.vdi          (BlueStacks 4)
```

**Close BlueStacks completely before editing.** An image that is in use must not be
changed behind the guest's back.

## Limits, stated plainly

* **ext4 only.** That covers Android `system.img`, BlueStacks and most emulator disks.
  erofs/f2fs/cramfs images are detected and refused rather than damaged.
* **No APK repacking.** Deleting `.apk` files and editing text is supported; changing
  what is inside an APK is another tool.
* **Adding into a hash-indexed folder** needs the folder rebuilt as a simple directory
  first. The app notices this and offers **Simplify folder index**, which keeps every
  entry (verified against e2fsck) and drops only the index.
* **Growing a file** allocates fresh blocks; **editing in place** is limited to the
  blocks the file already owns.
* **No partition-table surgery** — it edits filesystems inside partitions, it does not
  move or resize partitions.
* **The journal is not rewritten.** Safe for images that were shut down cleanly (a
  stopped BlueStacks). For an image pulled from a running device, check it read-only
  with `e2fsck -fn` first.

## Verification

```bash
cd tools/imagetool
python3 tests/selftest.py        # 27 checks, each write validated with e2fsck -fn
python3 tests/gui_smoke.py       # headless Qt: opens an image, walks the tree, screenshots
```

The self-test builds real ext4 images, applies every operation (add, mkdir, replace,
rename, delete, debloat, linearise a 400-entry hash-indexed folder), then runs
`e2fsck -fn` and fails on *any* output. It also round-trips sparse, VHD, VHDX, VDI,
MBR-partitioned and ISO images. CI runs it on Python 3.10 and 3.12, runs the GUI
headlessly on Linux, and builds the Windows executable on every push.

## Safety checklist

1. Copy `Root.vhd` somewhere safe before the first session (the app also does this).
2. Keep the emulator closed while editing.
3. Change one thing, boot, confirm — then the next.
4. If the emulator refuses to start, restore the `.bak-<timestamp>` file.
