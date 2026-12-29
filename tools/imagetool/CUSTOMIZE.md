# What you can customise, and exactly how

Everything below is done from the Armora Image Tool window unless it says otherwise.
The image is edited offline, so **close BlueStacks first**. The first change writes
`Root.vhd.bak-<timestamp>` next to the image; that file is your undo button.

Two file paths matter:

```
/system        the read-only Android system partition  ← what this tool edits
/data          app data and settings (in Data.vhd / Data.vdi on newer builds)
```

## Start here: look before you touch

**Toolbar → Image report… (Ctrl+I)**, or `py -3 -m imagetool audit Root.vhd`.

It prints what that particular image actually contains — which of the paths below exist,
the `build.prop` values that matter, how many packages and fonts there are, how many
hosts entries, how much is reclaimable by debloat, and how much free space is left for
adding files.

BlueStacks images keep everything under **`/android/system/...`** instead of `/system/...`;
the tool detects that root itself (`ANDROID /android/system` in the report, and the same
prefix in the image pill), so debloat and the report work on both layouts.

### What a BlueStacks `Root.vhd` holds

| Path inside the image | What it controls | What this tool can do |
|---|---|---|
| `/system/app/*`, `/system/priv-app/*` | preinstalled apps, launcher, system services | delete, disable (rename `.apk` → `.apk.off`), add your own APK, set `644` |
| `/system/etc/hosts` | DNS blocking, ad/telemetry domains | replace with a blocklist (grows automatically) |
| `/system/build.prop` | device model, locale, density, debug/secure flags | edit in place; grows when your text is longer |
| `/system/etc/permissions/*.xml` | which privileged permissions an app may hold | add `privapp-permissions-<pkg>.xml` |
| `/system/fonts/` | every font Android renders | replace a same-named TTF, add new ones |
| `/system/media/bootanimation.zip` | boot animation (if this build uses one) | replace |
| `/system/media/audio/{ringtones,notifications,alarms}/` | sound packs | add files, `644` |
| `/system/bin`, `/system/xbin` | su and helper binaries | add, replace, `chmod 755` |
| `/system/etc/init.d` | boot scripts — only run if the kernel supports it | add (no promise it executes) |
| `/system/framework/*.jar` | core framework | **do not touch** — signature/boot breaker |

`Data.vhd` / `Data.vdi` (a separate file next to `Root.vhd`) is where `/data` lives:
app data, settings databases. This tool can delete folders there (that resets an app)
but cannot edit SQLite databases.

---

## 1. Kill ads and telemetry (the highest-value tweak)

**How:** `paths` → open `/system/etc/hosts` → select it → **Replace file…** → pick
`tools/imagetool/presets/hosts-armora.txt` (or your own blocklist). Save nothing else.

* The file grows automatically; a 100 000-line blocklist is fine.
* Reboot the emulator; check with a browser that `doubleclick.net` fails to load.
* Honest limit: apps that use DNS-over-HTTPS (Chrome, some games) bypass the hosts
  file. Those need a Pi-hole-style DNS or app-level blocking.

## 2. Debloat

**How:** toolbar **Debloat…** → untick anything you might need → **Apply selection**.

The list has risk levels and a reason per item. Anything under *Core system* is never
preselected: `Settings`, `SystemUI`, `PermissionController`, `PackageInstaller`,
`MediaProvider`, `Shell`. Removing those breaks the boot, not just an app.

## 3. Disable a system app without deleting it

**How:** select the `.apk` inside `/system/priv-app/<Name>/` → **Rename…** → add `.off`
(`Foo.apk` → `Foo.apk.off`).

The package manager only scans `*.apk`, so the app stops existing on reboot while the
file stays there to restore later. Safer than deleting until you know you do not need
the app.

## 4. Make an app a system app (including a launcher)

**How:**
1. Go to `/system/priv-app`, click **Simplify folder index** if the tool asks (that
   folder is hash-indexed on a running image; this step keeps every entry and only
   drops the index so files can be added).
2. **New folder…** → `Armora` (or the package's name).
3. Open that folder → **Add file…** → pick the `.apk`.
4. **Permissions…** → `644` (APKs must not be executable).
5. Reboot. The app is now installed as a system app — it survives "clear data" and
   cannot be uninstalled by the user.

**Replacing the stock launcher:** add your launcher the same way, then either delete
`/system/app/Launcher3` **after** the new one is in place, or press Home and choose
the new launcher in the *Home app* setting. Never delete the only launcher first —
that leaves a black screen (fixable: restore the `.bak`).

## 5. Ad-blocking display, density, small ROM tweaks (`build.prop`)

**How:** open `/system/build.prop` → edit in the preview → **Save in place** (it grows
the file if your new lines make it longer).

Useful and safe:

```
ro.sf.lcd_density=240          # UI scale; 160 = big, 240 default, 320 = small/tight
qemu.sf.lcd_density=240        # some emulator builds read this one instead
ro.product.locale=en-US        # language/region reported to apps
ro.product.model=Pixel 7       # what apps see as the device name
ro.product.manufacturer=Google
```

Use with care (can break Play certification, do not expect it to fool banking apps):

```
ro.debuggable=1                # enables some debugging paths
ro.secure=0
```

Do **not** touch `ro.build.version.*`, `dalvik.vm.*` heap sizes, or anything about
ABI/CPU — the emulator's graphics and VM setup read these and a wrong value means no
boot.

## 6. Fonts, ringtones, alarms, notifications

| What | Where | Mode |
|---|---|---|
| Fonts | `/system/fonts/` — replace `Roboto-Regular.ttf` etc. with a same-named TTF | `644` |
| Ringtones | `/system/media/audio/ringtones/` — **Add file…** | `644` |
| Notifications | `/system/media/audio/notifications/` | `644` |
| Alarms | `/system/media/audio/alarms/` | `644` |

Fonts must keep the family name inside the file, otherwise Android still shows Roboto.
Font files are often hash-indexed folders' children, so use **Replace file…** rather
than deleting + adding where the folder is indexed.

## 7. Boot animation

If `/system/media/bootanimation.zip` exists, select it → **Replace file…**. The zip
must contain `desc.txt` plus `part0/` frames in exactly that structure, or you get a
black screen during boot instead of an animation. On many BlueStacks builds the splash
is drawn by the emulator itself, not from the image — if nothing changes after a
reboot, that is why.

## 8. Privileged permissions for a system app

**How:** create `/system/etc/permissions/privapp-permissions-<pkg>.xml` with
**Add file…** (mode `644`), in this exact shape:

```xml
<permissions>
  <privapp-permissions package="com.example.app">
    <permission name="android.permission.WRITE_SECURE_SETTINGS"/>
  </privapp-permissions>
</permissions>
```

Android 9+ refuses privileged permissions that are not allowlisted, so this is the
supported way to give a system app real power. Get the package name wrong and it is
silently ignored (check `adb logcat | grep -i privapp`).

## 9. Reset an app by clearing its data

`Data.vhd` (or `Data.vdi`) can be opened with the same tool. Deleting
`/data/data/<package>` and `/data/user/0/<package>` resets an app completely.
Files are deletable, but SQLite databases and `SharedPreferences` XML inside those
folders are not editable as SQL — do not hand-edit them.

## 10. Repair and rollback

* **Undo everything:** close the emulator, delete the edited image, rename
  `Root.vhd.bak-<timestamp>` back to `Root.vhd`.
* **Emulator boots but an app crashes:** the debloat was too aggressive — restore and
  apply fewer categories.
* **Want a second opinion on an image:** on Linux/macOS run `e2fsck -fn <image>`; it
  should print nothing but the counters.

---

## What this tool cannot customise (and why)

| Wanted | Reality |
|---|---|
| Android version, kernel, GPU driver | Needs a different image/vendor build, not a file edit |
| Edit inside an APK (icons, strings, permissions) | APKs are signed; you need `apktool` + re-sign on your PC, then **Replace file…** |
| System settings like animation speed, DPI *display*, navigation mode | Those live in `/data` as SQLite; set them in the Android Settings app |
| `init.d` scripts | Only run if the kernel/ramdisk supports it; BlueStacks generally does not |
| Bypass Play Integrity / SafetyNet | Hardware-backed attestation; property spoofing is not enough |
| erofs / f2fs / cramfs system images | Not implemented — refused rather than damaged; convert with `qemu-img`/`simg2img` where possible |
| Journal recovery on a dirty image | Not rewritten by this tool — use a cleanly shut-down image |

## Shortcut: the CLI does the same things

```bat
py -3 -m imagetool replace Root.vhd /system/etc/hosts presets\hosts-armora.txt
py -3 -m imagetool mkdir   Root.vhd /system/priv-app/Armora
py -3 -m imagetool simplify Root.vhd /system/priv-app
py -3 -m imagetool add     Root.vhd /system/priv-app/Armora/Armora.apk Armora.apk
py -3 -m imagetool chmod   Root.vhd /system/priv-app/Armora/Armora.apk 644
py -3 -m imagetool scan    Root.vhd
```
