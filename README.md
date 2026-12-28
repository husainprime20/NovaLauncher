# Armora Launcher

An ultra-lightweight Android home screen launcher: painted aurora wallpaper, an ambient
particle layer, a scalloped analog clock over gradient typography, a floating glass
taskbar, a companion character, and an app drawer that opens instantly. Five gradient
themes, four falling effects, drawer search, app long-press actions, and a real settings
screen — all switchable in-app. The drawer closes with a swipe down, long-press an app for
info / pin / hide / uninstall, and the clock sizes itself to the screen.

![Home screen design mock](docs/design/home-mock.png)

*Design mock, not a device screenshot: it is rendered from the same drawing math
`AuroraView` uses, with the real mascot asset and the real dock metrics.*

## Look

- **Aurora wallpaper** — five additive ribbons drawn as blurred strokes over a two-tone
  gradient, finished with a centre bloom, a vignette and a floor fade (`AuroraView`).
  Rendered **once** into a half-resolution bitmap and blitted, so it costs nothing per frame.
- **Ambient layer** (`ParticleView`) — stars, snow, petals or glow orbs, with parallax depth,
  sway and (for stars) twinkle. Hard-capped at 30 fps and paused whenever the launcher is
  backgrounded or the drawer is open.
- **Glass taskbar** — a translucent pill with a hairline edge: the three most recently used
  apps, a divider, the drawer key and settings.
- **Analog clock** (`AnalogClockView`) — the scalloped twelve-petal rosette from the
  reference: a quadratic-curve silhouette filled with a vertical gradient, a gradient rim, a
  hairline inner ring, twelve numerals and two gradient hands. Redraws on a five-second beat
  and stops when detached.
- **Gradient typography** (`GradientText`) — the wordmark, the digital time and the date are
  filled with a vertical `accent → accent2` gradient plus a soft glow, rebuilt only on size or
  theme change.
- **Typographic wordmark** — tracked small caps between fading hairlines.
- **Companion** — Armora (white-haired gothic figure with a katana) or Aetheron (chibi), or
  none. Transparent PNGs in `drawable-nodpi/`.
- **Drawer** — a full-height liquid-glass sheet that opens all the way to the top, 4–7 column
  grid, staggered fade-and-rise entrance and a glass search field that filters the grid in
  place. **Swipe down closes it** — on the grabber, on the drawer's empty areas, on the search
  row, or on the grid when it is already scrolled to the top — and so does tapping the grabber
  or the scrim.
- **App menu** — long-press any app (in the drawer or the dock) for a bottom-sheet card: Open,
  App info, Pin to dock, Hide from drawer, Uninstall. Hidden apps are managed from Settings
  and are only hidden *inside Armora* — Android still lists them.
- **Liquid glass** — the sheet and the taskbar are [GlassDrawable]s: the blurred wallpaper
  sampled *in place* behind each panel (a `BitmapShader` with a local matrix, so the sheet
  shows the wallpaper that is actually behind it), a **gradient** tint, a specular sheen, an
  accent catch-light along the top edge and a soft halo bleeding outside the panel. The blur
  is a downscale plus three separable box-blur passes, computed once per palette/size change
  and shared by both panels — never per frame.

### Themes

| Preset | Palette |
|---|---|
| **Armora** *(default)* | void black, silver-white, monochrome |
| Aetheron | violet neon |
| Sakura | pink blossom |
| Abyss | cyan |
| Ember | amber |

Each preset is a full gradient palette, not a single accent: `accent` at the head and
`accent2` at the tail feed the clock, the wordmark, the selected chips and the glass rim;
`tintTop`/`tintBottom` feed the panel tint; `ribbons` feed the wallpaper. Themes swap every
colour at runtime — panels are drawn with `GradientDrawable` and shaders in code rather than
fixed `@color` references, because XML colours cannot change at runtime.

## Settings

Open the gear in the taskbar. Every preference is a row in a grouped, scrolling list —
section headers, choice chips, switches and action rows — and everything applies the moment
you return home.

| Section | Rows |
|---|---|
| **Appearance** | Theme (5 presets) · Background (painted aurora / system wallpaper) · Colour intensity (soft / rich / vivid) · Gradient accents (on / off) |
| **Motion** | Falling effect (stars / snow / petals / orbs / none) · Particle density (low / medium / high) |
| **Home screen** | Companion (Armora / Aetheron / none) · Clock face (both / digital / analog) · App sort (name / most used) · Grid columns (4–7) · UI zoom (85 / 90 / 100 %) · 24-hour clock · Show date |
| **Advanced** | Apply theme as wallpaper · System theme and VHD images (explainer) · **Hidden apps** (tap to unhide) · About (version) · Reset to defaults |

Reset asks for confirmation and wipes the whole preference file, so it restores the real
defaults rather than a hand-maintained second copy of them.

### Design system

The UI is built on two resource files, not ad-hoc numbers:

- `values/dimens.xml` — a spacing scale (`space_xxs` 2 dp … `space_xxl` 28 dp), a type scale
  (`text_caption` 8 sp … `text_display` 46 sp), plus `row_height` and `icon_action`.
- `values/styles.xml` — `Text.Wordmark`, `Text.Section`, `Text.RowTitle`, `Text.RowSubtitle`,
  `Text.Caption`.
- `Gradients` (Kotlin) — the one place that knows how the two accent stops become shaders,
  chips, rims and alpha. Every custom view asks it; nothing hard-codes a blend.

Screens are `<include>`-free and hand-composed, but every margin, size and letter-spacing in
them comes from those scales. Settings itself is data-driven: `SettingsRow` is a sealed class
(`Header`, `Choice`, `Toggle`, `Action`) and `SettingsAdapter` binds it, so adding a preference
is one row in `buildRows()` — no new layout, no new click wiring.

![Settings screen design mock](docs/design/settings-mock.png)

*Design mock of the settings list: section rules, choice chips, switches and action rows on
the live palette.*

## Why it feels fast

This is the part that matters on an emulator or a cheap device:

1. **The drawer is an overlay in the same window**, not a second activity. Opening it is one
   `visibility` flip plus two ~200 ms animations, with no window creation, theme resolution or
   fresh `PackageManager` query in the way. A translucent activity — the obvious
   implementation, and what most tutorials show — is measurably slower to open.
2. **The app list is cached** in memory for 60 s (`AppRepository`), so only the first open of
   the process waits on PackageManager. The sheet animates immediately regardless; the grid
   fills in behind it.
3. **Icons are decoded lazily.** A small request (the dock asking for three icons) never pays
   for decoding a hundred app icons, and only full list loads populate the cache.
4. **The particle layer is capped at 30 fps** and paused when it cannot be seen. Unthrottled
   `postInvalidateOnAnimation` at 60–240 fps is the single biggest avoidable battery and CPU
   cost in a launcher, and on an emulator it is what makes everything else feel laggy.
5. **The wallpaper is pre-rendered** into a half-resolution bitmap (~2.5 MB at 1080×2400) and
   blitted; blurred ribbons are never rasterised per frame.
6. **Rotation is handled in place** (`configChanges`), so the wallpaper bitmap and the loaded
   app list survive it.
7. **Glass is pre-blurred, not per-frame.** One ~200 KB blurred copy of the wallpaper backs
   both panels; the shader matrix means no per-panel capture or blur.
8. **The home layout is weight-based, not offset-based.** The wordmark sits at the top, the
   clock is centred in the remaining space and the dock is the last row, so the digital time
   can never slide under the dock on a short or wide window. The clock face and the digital
   type are sized from that measured height (`fitClock`).
9. **Shaders are built on size, not on draw.** The clock's rosette path, its rim/face
   gradients, the numeral positions and every glass gradient are computed in
   `onSizeChanged`/`onBoundsChange`; a redraw allocates nothing and the clock only wakes five
   times a minute.

## System theme, wallpapers and "the VHD files"

Two different things are easy to conflate here:

**What Armora owns.** Everything the launcher draws — wallpaper, glass panels, chips,
switches, text — is themed at runtime from `ThemePreset.palette()`. Change the theme and those
colours change immediately, no restart, no resource reload.

**What Android owns.** The *system* theme — dark mode, the accent colour, status bar icons,
notification shade, Settings app — does not live in any app. It lives in `Settings.Secure` /
`Settings.Global`, in Resource Overlay (RRO) packages installed on the system partition, and in
the framework resources compiled into `framework-res.apk`. On an emulator or a device flashed
from an image, all of that is inside the disk image itself: `system.img`, `product.img`,
`vendor.img`, the ramdisk, or the emulator's `.img`/VHD container. That is the file set the
"edit the VHD" idea refers to — and it is genuinely where system theming lives.

A launcher runs as an unprivileged app with no `WRITE_SECURE_SETTINGS` and no write access to
`/system`, so it **cannot** rewrite those files at runtime. `SettingsActivity` says so plainly
instead of shipping a switch that does nothing. The real paths are:

1. **ADB (no root)** — night mode and several accent keys are writable:
   ```bash
   adb shell settings put secure ui_night_mode 2      # 1 = light, 2 = dark
   adb shell cmd overlay list                         # list RRO overlays
   adb shell cmd overlay enable <package>/<overlay>   # flip one on
   ```
2. **Root or Shizuku** — with `WRITE_SECURE_SETTINGS` granted, an app can write the same
   `Settings.Secure` keys itself. It still cannot install a system overlay without a reboot
   and a system-level install.
3. **Edit the image (the VHD route)** — mount `system.img` (or the VHD), add or replace an
   overlay APK under `/system/product/overlay/`, edit the framework colours or the default
   `themes.xml`, repack the image, then cold-boot. This changes the theme for every app on the
   device, and it is the only way to change things like the default accent for good.
   Boot-loop risk is real: keep an untouched copy of the image.

**What the launcher *can* do, and does:**

- **Apply theme as wallpaper** — renders the current palette off-screen with `AuroraView` and
  pushes it to `WallpaperManager` (`SET_WALLPAPER` is a normal permission, no prompt).
- **Read the system wallpaper** — the "System" background option paints the real wallpaper
  (capped at 1080 px wide) and the glass panels blur it like any other backdrop.

If you want the system UI to follow the launcher palette, the honest answer is: set the
wallpaper from here, then flip dark mode and an accent overlay over ADB as above. Anything
more needs root or an edited image.

## Why it's "ultra-lite"

- No third-party UI libraries — no image loading, animation or Material library. Just AndroidX
  core, AppCompat, RecyclerView and coroutines.
- Entrance animations use plain `View.animate()` (hardware-accelerated `ViewPropertyAnimator`),
  not Lottie or MotionLayout.
- Nothing is drawn until it is needed: the drawer sheet is `invisible` (laid out, so its height
  is known, but not drawn) and the ambient layer parks itself when hidden.

## How the pieces fit

- `HomeActivity` — the home screen. Registered with `HOME` + `LAUNCHER` in the manifest, which
  is what lets Android offer it as a launcher choice. Owns the wallpaper, particles, clock,
  taskbar and the drawer overlay.
- `AuroraView` / `ParticleView` — the wallpaper and the ambient particles; both plain `View`
  subclasses with no libraries.
- `AnalogClockView` — the scalloped analog face: cached rosette path, cached shaders, hands
  redrawn on a five-second beat.
- `GradientText` + `Gradients` — gradient-filled text and the shared colour maths.
- `AppAdapter` — RecyclerView adapter for the icon grid: staggered entrance animation capped so
  long lists do not feel slow, in-place label filtering for the search field, and long-press
  callbacks.
- `AppRepository` — PackageManager query, icon decoding and the app-list cache, all on
  `Dispatchers.IO`.
- `AppMenu` — the long-press bottom sheet: Open / App info / Pin / Hide / Uninstall.
- `DockStore` — apps pinned to the taskbar; pinned slots come first and recents fill the rest.
- `HiddenApps` — the hidden-app set; `UsageStore` — launch counts that drive the "most used"
  sort; `RecentsStore` + `AppLauncher` — what you launched last, newest first.
- `Prefs` + `ThemePreset.palette()` — every setting and every colour, in one place.
- `SettingsRow` + `SettingsAdapter` — the settings model (sealed: header / choice / toggle /
  action) and the adapter that renders it with the live palette.
- `SettingsActivity` — the settings screen: a single list, grouping, chips, switches, an
  explainer sheet, and confirmation for destructive actions.
- `values/dimens.xml` + `values/styles.xml` — the spacing and type scales and text styles every
  screen uses.
- `GlassDrawable` + `Blur` — the frosted-glass panels and the box blur behind them.

## Compatibility

`minSdk` is **24** (Android 7.0 Nougat); `targetSdk` is 34. The adaptive launcher icon
(`mipmap-anydpi-v26/ic_launcher.xml`) only applies on API 26+; older devices fall back to the
flat vector at `res/mipmap/ic_launcher.xml`.

## Build the APK on GitHub (no local toolchain needed)

`.github/workflows/build.yml` builds a debug APK on every push, on pull requests, and on demand:

1. Open the **Actions** tab → **Build APK** → **Run workflow** (or just push a commit).
2. When the run turns green, download the **`Armora-debug-apk`** artifact — that zip contains
   `app-debug.apk`, ready to sideload:
   ```bash
   adb install -r app-debug.apk
   ```
3. Pushing a tag (`git tag v2.4 && git push origin v2.4`) additionally publishes a GitHub
   Release with the APK attached.

The workflow installs JDK 17 and the Android SDK, then runs `./gradlew assembleDebug` with the
committed Gradle 8.7 wrapper. It also verifies the artifact with `aapt2`/`apksigner` — package
id, min SDK, target SDK, launchable activity, `HOME` category, `classes.dex` and a valid
signature — so a non-launcher or unsigned APK fails the build rather than shipping.

## Building from the command line (no Android Studio required)

1. Install a **JDK 17** and the **Android SDK command-line tools** (no IDE), laid out as:
   ```
   <sdk-root>/cmdline-tools/latest/bin/sdkmanager
   ```
2. Install the SDK packages:
   ```bash
   export ANDROID_HOME=<sdk-root>
   export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"
   yes | sdkmanager --licenses
   sdkmanager "platform-tools" "platforms;android-34" "build-tools;34.0.0"
   ```
3. Point Gradle at the SDK — either create `local.properties` (`sdk.dir=/path/to/android-sdk`,
   not committed) or just set `ANDROID_HOME`.
4. Build and install:
   ```bash
   ./gradlew assembleDebug
   adb install -r app/build/outputs/apk/debug/app-debug.apk
   ```
5. Press the device Home button to choose the default launcher, or set it in
   Settings → Apps → Default apps → Home app.

For a signed release build, run `./gradlew assembleRelease` after adding a signing config to
`app/build.gradle.kts` (this project does not ship one).

## Easy things to customize next

- **Palette**: `ThemePreset.palette()` in `Prefs.kt` — each preset is one `Palette` object:
  two accent stops, two glass tints, six ribbons and a glow.
- **Clock**: `AnalogClockView` — `PETALS`, the valley/control radii, `TICK_MS`, and the hand
  lengths as fractions of the face radius.
- **Aurora shape**: the `RIBBONS` table at the bottom of `AuroraView` (baseline height, diagonal
  slope, wave amplitude, stroke thickness in dp, bend direction).
- **Particle look**: the per-kind branches in `ParticleView.drawParticle`, counts in the
  `*_COUNT` constants, frame cap in `FRAME_MS`.
- **Dock contents**: `DOCK_SIZE` in `HomeActivity`; the layout is under `@id/dock`.
- **Branding**: `app_name` / `wordmark` in `res/values/strings.xml`, icon in `mipmap*` and
  `drawable/ic_launcher_foreground.xml`.
- **Spacing and type**: `values/dimens.xml` — one scale drives every screen.
- **A new preference**: add a `SettingsRow.Choice`/`Toggle`/`Action` in
  `SettingsActivity.buildRows()` and handle its key in `onChoice`/`onToggle`/`onAction`.

## Known limitations

- No home-screen widgets.
- No folders. The drawer sorts by name or by usage; the dock takes up to three pinned apps
  plus recents.
- Hidden apps are hidden in Armora only — a launcher cannot remove an app from Android's own
  app list or from the Play Store.
- System-wide theming (dark mode, accent overlays) needs ADB, root or an edited system image —
  see the section above. The launcher will not pretend otherwise.
- Settings are stored per-device in `SharedPreferences`; there is no export/import yet.
