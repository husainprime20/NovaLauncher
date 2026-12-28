# Aetheron Launcher

An ultra-lightweight Android home screen launcher with a violet-aurora wallpaper, a floating
glass taskbar, and a swipe-up, animated app drawer.

## Look

![Home screen design mock](docs/design/home-mock.png)

*Design mock, not a device screenshot: it is rendered from the same drawing math
`AuroraView` uses, with the real mascot asset and the real dock metrics.*

The shell is styled after the AETHERON desktop: void-black ground, violet neon, hairline
glass panels and a chibi companion in the corner.

- **Aurora wallpaper** — five additive ribbons drawn as blurred bevelled strokes over a
  violet-to-black gradient, finished with a centre bloom, a vignette and a floor fade
  (`AuroraView`).
- **Snow** — 46 drifting flakes and asterisks advanced by real frame deltas (`SnowView`),
  paused in `onPause` so a launcher sitting on screen is not burning battery.
- **Glass taskbar** — a translucent pill with a single hairline edge, holding the four most
  recently launched apps, a divider, and the drawer key.
- **Wordmark + glow clock** — `AETHERON` in tracked small caps between fading hairlines, over
  a thin, light-weight clock with a neon bloom (`setShadowLayer`).
- **Companion** — the chibi mascot in the lower right, a transparent PNG in `drawable-nodpi/`.
- **Drawer** — the same glass treatment: a sheet with rounded top corners and a hairline
  border, five-column icon grid, staggered fade-and-rise entrance.

Both heavy visuals are rendered **once** and cached (the aurora into a half-resolution bitmap,
~2.5 MB at 1080×2400) rather than animated on the GPU — the styling costs no per-frame work
beyond the snow.

## Why it's "ultra-lite"
- No third-party UI libraries (no image-loading libs, no animation libs) — just AndroidX core + RecyclerView + coroutines.
- App list is queried and icons decoded off the main thread (`AppRepository`), so the UI never stutters loading it.
- Entrance animations use plain `View.animate()` (hardware-accelerated `ViewPropertyAnimator`), not heavier frameworks like Lottie or MotionLayout.
- The drawer is a translucent `Activity`, not a persistent always-inflated view — nothing is drawn until you open it.

## How the pieces fit
- `HomeActivity` — the actual home screen. Registered with `HOME` + `LAUNCHER` intent filters in the manifest, which is what lets Android offer it as a launcher choice. Paints the aurora and snow, runs the wordmark and glow clock, and builds the taskbar; detects an upward swipe (or the taskbar's grid key) to open the drawer.
- `AuroraView` / `SnowView` — the wallpaper and the snowfall, both plain `View` subclasses with no libraries.
- `RecentsStore` + `AppLauncher` — the dock shows the apps you launched last (newest first, SharedPreferences), falling back to the first few installed apps on a fresh install.
- `AppDrawerActivity` — translucent activity that slides a sheet up from the bottom over a dimmed scrim, using a Material-style decelerate curve. Tap the scrim or press back to slide it back down.
- `AppAdapter` — RecyclerView adapter for the icon grid, with a subtle staggered fade+rise-in animation per icon as it appears (capped delay so long app lists don't feel slow).
- `AppRepository` — loads installed apps via `PackageManager` on a background dispatcher.

## Compatibility
`minSdk` is **24** (Android 7.0 Nougat) — the app now installs and runs on 7.0/7.1 devices, not just 26+. The adaptive launcher icon (`mipmap-anydpi-v26/ic_launcher.xml`) only applies on API 26+; devices below that fall back to the flat vector icon at `res/mipmap/ic_launcher.xml` automatically (no code changes needed elsewhere — nothing else in the source used an API 26+ call).

## Build the APK on GitHub (no local toolchain needed)
`.github/workflows/build.yml` builds a debug APK on every push, on pull requests, and on demand:

1. Open the **Actions** tab → **Build APK** → **Run workflow** (or just push a commit).
2. When the run turns green, open it and download the **`LiteLauncher-debug-apk`** artifact —
   that zip contains `app-debug.apk`, ready to sideload:
   ```bash
   adb install -r app-debug.apk
   ```
3. Pushing a tag (`git tag v1.0 && git push origin v1.0`) additionally publishes a GitHub
   Release with the APK attached, so it can be installed straight from the release page.

The workflow installs JDK 17, the Android SDK (platform 34 + build-tools 34.0.0) and Gradle 8.7,
then runs `./gradlew assembleDebug` using the committed wrapper (falling back to the system
Gradle if the wrapper jar is ever unusable). It prints the APK's size and SHA-256 in the log.

## Building from the command line (no Android Studio required)
This project already ships a Gradle wrapper (`gradlew` / `gradlew.bat` / `gradle/wrapper/`), so you only need a JDK and the Android SDK command-line tools — not the Android Studio IDE.

1. **Install a JDK 17** (Temurin/Adoptium works well). Confirm with `java -version`.
2. **Get the Android SDK command-line tools** (no IDE): download "Command line tools only" from https://developer.android.com/studio#command-tools, unzip it, and lay it out as:
   ```
   <sdk-root>/cmdline-tools/latest/bin/sdkmanager
   ```
3. **Install the required SDK packages**:
   ```bash
   export ANDROID_HOME=<sdk-root>
   export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"
   yes | sdkmanager --licenses
   sdkmanager "platform-tools" "platforms;android-34" "build-tools;34.0.0"
   ```
4. **Point Gradle at the SDK** — create `local.properties` in the project root (this file is machine-specific, don't commit it):
   ```
   sdk.dir=/path/to/your/android-sdk
   ```
   (On Windows use `sdk.dir=C\:\\path\\to\\android-sdk`, or just set the `ANDROID_HOME` environment variable instead — Gradle will pick it up.)
5. **Build the APK**:
   ```bash
   ./gradlew assembleDebug        # macOS/Linux
   gradlew.bat assembleDebug      # Windows
   ```
   The output APK lands at `app/build/outputs/apk/debug/app-debug.apk`.
6. **Install it** on a connected device/emulator with adb:
   ```bash
   adb install -r app/build/outputs/apk/debug/app-debug.apk
   ```
7. To actually use it as your launcher: after installing, press the device Home button — Android will ask you to choose a default launcher, or you can set it in Settings → Apps → Default apps → Home app.

For a signed release build instead of debug, run `./gradlew assembleRelease` (you'll need to configure a signing config in `app/build.gradle.kts` first, since this project doesn't ship one).

## Easy things to customize next
- **Icon size / grid columns**: `GRID_COLUMNS` in `AppDrawerActivity` (currently 5) and `DOCK_SIZE` / `DOCK_SLOT_DP` in `HomeActivity`.
- **Colors / theme**: `res/values/colors.xml` — void black with violet neon (`accent`), glass panels (`panel`, `panel_glass`) and hairlines (`hairline`).
- **Aurora tuning**: the `RIBBONS` table at the bottom of `AuroraView` — each entry is baseline height, diagonal slope, wave amplitude, stroke thickness (dp), colour and bend direction. Add an entry for another band.
- **Snow density**: `FLAKE_COUNT` in `SnowView`.
- **Branding**: `res/values/strings.xml` (`app_name`, `wordmark`) — the launcher is labelled *Aetheron*; change these two strings to rebrand, the icon lives in `mipmap*` and `drawable/ic_launcher_foreground.xml`.
- **Wallpaper**: `HomeActivity` currently shows a flat background + clock only (by design, to stay light) — you can read the system wallpaper via `WallpaperManager` and set it as the root background if you want it to look like a real home screen.
- **App icon**: swap `ic_launcher_foreground.xml` for your own vector or PNG mipmaps.
- **Swipe sensitivity**: the fling thresholds (`deltaY > 120`, `velocityY < -600`) are in `HomeActivity.onFling`.

## Known limitations (intentionally left out to keep v1 lite)
- No home-screen widgets support.
- No icon long-press menu (uninstall/app info shortcuts) yet — easy to add via `pm.getLaunchIntentForPackage` + a `PopupMenu`.
- No persisted custom app order/folders — grid is always alphabetical, and dock slots are derived from recents rather than pinned by hand.
- No wallpaper picker — the aurora is painted, not read from `WallpaperManager` (the companion PNG is a fixed asset at `drawable-nodpi/aetheron_mascot.png`).
