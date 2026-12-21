# Changelog

## Unreleased

### New web UI
- **A simpler page.** The web UI is rebuilt (Vite + TypeScript + Preact, bundle committed in `orcpixels/static/`) with three tabs: Home, Menu and Settings.
- **Controls always in reach.** A dock keeps power, brightness and the connection button on every screen. Tabs sit at the bottom on a phone and in a left rail on a wide window.
- **Menu.** Tiles for Text, Clock and To-do. Animations and Images show as coming later; the built-in animations and images are not offered.
- **Richer Text screen.** Four fonts (Classic, Tiny, Bold, Retro), sizes up to 9 where they fit the panel, 16 colour swatches plus a picker for the text and for the background, and five motions: Still, Scroll left, Scroll up, Blink and Fade, each at Slow, Medium or Fast. Moving text is drawn here as a looping GIF (at most 120 frames) and sent to the sign; the preview plays the same GIF. `/api/text/fonts` now returns fonts, colours, motions and speeds, and `/api/text` takes `motion` and `motion_speed`.
- **Follows your system.** Light or dark, neutral and quiet.
- **Long to-do tasks slide.** A task too wide for the 64x64 screen now slides sideways (resting at both ends) instead of being cut off; short tasks stay still. The web preview animates the same way.
- **64x64 displays only.** On another size the page says so and sends nothing.
- **Clock backgrounds and layouts.** Clock faces get six drawn backgrounds (black, night sky, gradient, grid, rain streaks, dusk) and four more layouts: stacked, big date and split for the digital face; numerals and big date for the analog face. Saved clock settings keep their look.
- **Clock previews.** Each clock layout, background and shape is shown as a 64x64 picture on the Clock screen, so you see it before choosing it.
- **Weather screen.** Menu > Weather draws Environment Canada's current conditions (api.weather.gc.ca, Canada only) on the sign as a looping animation: sunny, clear night, partly cloudy, cloudy, fog, rain, thunderstorm or snow, with the place name, temperature and feels like. It updates itself when the weather changes. The preview can show each look.
- **Looks for weather and clock.** The weather screen can draw Glass forecast, a 64x64 sky that follows the time of day (dawn and dusk set by your home's sunrise and sunset) with today's high and low and the next four hours; the clock can draw Nap cat clock, a cat asleep on the last digit over a rooftop skyline. Weather picks its look with `POST /api/weather/look` (`GET /api/weather` lists `looks` and the chosen `look`); the clock has `look` in its config; `preview.png` takes `look` (and `condition` for weather). Studio scenes use the chosen weather look in a full-size slot. Classic stays the default and its pictures are unchanged.
- **Look pickers.** The Weather page has a Look row of 64x64 thumbnails (Classic first, then every look `GET /api/weather` lists); a click saves it with `POST /api/weather/look` and updates the sign if the weather is showing. The old "Preview look" buttons are now "Preview weather". The Clock page has a Look row above Face; Classic keeps every control, another look shows only 24-hour, Date and Weather. `GET /api/clockface` now lists `looks`.
- **Four cozy looks.** Two more weather looks and two more clock looks, 64x64 only and drawn in code: Window nook (a view from a warm room, with the high and low when the forecast has them) and Terrarium (the weather in a glass jar, the temperature on a tag) for the weather screen, and Hearth (a fireplace with the time over the mantel) and Day arc (the sun or moon on an arc over hills, with the home's next sunrise or sunset, left out without a home location) for the clock. Weather looks show the temperature and condition, never the clock time; the clock looks follow the face's 24-hour and Date settings. Each weather loop is 10 frames, at most 15 KB in every weather, and closes without a seam.
- **Hearth's fire moves.** On the Clock screen, Hearth is now a loop of 8 frames (1 second, about 7 KB) sent again each minute with the new time: the flames flicker, two sparks rise, the candle wavers and the firelight on the bricks swells, while the framed digits and date stay still. Over Bluetooth the loop takes about 7 seconds to arrive (the still took about 1), so the new time shows that much after the minute. The Clock page's preview and the Hearth thumbnail play the same loop from the new `GET /api/clockface/preview.gif`, and `GET /api/clockface` lists the moving looks in `animated_looks`. A Studio clock slot with Hearth stays one picture a minute.
- **Nap cat and Day arc move.** On the Clock screen both are now loops of 12 frames (3 seconds, 9 to 12 KB) sent again each minute with the new time. Clouds drift across both skies, small ones that form and melt when the sky is clear. The cat breathes, its tail sways and its Z floats up; on Day arc the sun or moon glides up to two pixels along the arc either side of the hour, and the stars twinkle. The time, the date, the sunrise or sunset line and the scenery hold still. Over Bluetooth a loop takes about 8 to 11 seconds to arrive (the still took about 1), so the new time shows that much after the minute. The Clock page's preview and both thumbnails play the same loops. A Studio clock slot with either look stays one picture a minute.
- **The digital clock's colon blinks.** On the Clock screen, the digital face's classic and big date layouts blink the colon between the hours and minutes once a second: lit for half a second, dark for half a second. The face goes out each minute as a loop of two frames (0.6 to 2.8 KB) in place of one picture; the digits, date, weather line and background hold still. The Clock page's large preview blinks the same way (`GET /api/clockface` lists the layouts in `blinking_layouts`), and its thumbnails stay still. Stacked and split have no colon and stay one picture a minute, as do analog faces and Studio clock slots.
- **The colon blinks on Hearth, Nap cat and Day arc too.** The same half second lit and half second dark, inside each look's moving loop and without a break where the loop repeats, on the display and in the Clock page's preview and thumbnails. The digits, the date and Day arc's sunrise or sunset line hold still.
- **Five outdoor weather looks.** The weather screen can also draw Meadow hills, Pine hollow, Lamplight lane, Still lake and Shoreline: 64x64 scenes that follow the hour and the weather (campfire out and tent lantern lit in rain, umbrella folded in bad weather, wet-street reflections, rain rings on the lake, fireflies on clear nights, a lighthouse beam after dark), with the temperature and condition at the top left. Each is a 5 or 6 frame loop that fits one Bluetooth send in all eight conditions. Pick them with `POST /api/weather/look` (`hills`, `forest`, `town`, `lake`, `beach`).
- **Calendar screen.** Menu > Calendar draws the current month on the sign as a plain calendar of days with today boxed. It reads no calendar account or link and shows no appointments or events; it redraws when the date changes.
- **Moon page.** The calendar screen has a second look beside the month grid (still the default, unchanged): a tear-off page for today's date under the real moon phase, the dark side faintly lit by earthshine, with the percent lit. It is one still picture, drawn once a day from `livefeeds.moon_phase` and the home time zone's date, at 64x64 only. The Calendar page has a Look row with both thumbnails; `POST /api/calendar/look` saves it (`GET /api/calendar` lists `looks` and the chosen `look`), `preview.png` takes `look`, and a 64x64 calendar slot on the Studio stage uses it.
- **Widget sizes.** The clock, to-do, weather and calendar drawings can now also be made at 32x32, 64x32 and 32x64 (in code: `render(..., size=)`), using the 3x5 font; the 64x64 pictures are unchanged. Smaller weather widgets are still pictures. Nothing on the page uses them yet; scenes built from them come next.
- **Stage engine.** `/api/stage` saves scenes (one of eight layouts: full, two wide, two tall, wide or tall plus two small in either order, four small; a clock, to-do, weather or calendar widget in each slot), draws each as one 64x64 picture and rotates them on the sign every 10 to 600 seconds (default 30). It redraws when the clock minute or a widget's data changes and stops by itself when anything else is sent to the sign. Only a one-widget full-size weather scene animates. `/api/stage/start?scene=N` begins at scene N.
- **Studio page.** Menu > Studio turns rotation on or off, sets how long each scene stays (10 to 600 seconds), and lists the scenes with a picture of each. Per scene you pick one of eight layouts, a widget for each slot, Show now (starts rotation at that scene), Move up, Move down or Delete. Edits save as you make them.
- **Kept:** now showing, text, Live Data (with weather on Home), OrcSDR Live and connection, displays, home location, updates.
- **Gone from the page:** presets, playlists, the converter and the image creator. Their API routes stay.
- **Brightness schedule.** Settings sets a day and a night brightness with a start time each, at local time, with an "Also on weekends" toggle. The level is sent when day or night starts while OrcPixels runs; a manual change holds until the next start.
- **Clock faces.** On the Clock screen, draw a digital or analog face, pick its colours, frame shape (plain, square, rounded, circle) and marks, and optionally add the date and a weather line (from your home location). The face is redrawn once a minute until something else takes the display. The display's own clock stays below it.
- **To-do list.** Add, tick and delete tasks on the To-do tile in the Menu. They are saved on the PC and drawn on the sign: a small clock on top and the first five open tasks below, redrawn on every change and each minute.

### Metric units on every screen
- **Weather in Celsius and km/h.** The Live weather now and forecast screens, the clock face's weather line and the world weather screens show Celsius and km/h in every country. The US forecast is now asked for in Celsius and km/h; world weather no longer switches to Fahrenheit and mph in the US.
- **Metres and kilometres.** Tide heights and river levels are in metres (river gauges that report feet are converted), aircraft altitude is in metres, and FT8 distances are in kilometres. The `livedata_ft8_units` setting is gone; a saved value is ignored.
- **Presets.** The Crater Lake and Mount Hood presets show 594 M and 3429 M instead of feet.

## 0.2.7 (2026-11-10)

### Sign freezes and reconnect loops
- **One reconnect owner.** Only the link keeper reconnects. A failed send, a Live frame or a status check no longer opens its own connection, which used to stack up to 300 connects an hour against a sign that wasn't answering. Commands wait briefly for a ready link, then fail fast with "sign link down".
- **The sign must answer.** A link counts as ready only after the sign replies. Live pauses until then. The display keeps its registered size instead of falling back to 64x16.
- **Escalating backoff.** Retries wait 5 s, then 10, 20, 40 and so on, up to 3 min with jitter. The delay resets only when the sign answers again.
- **Stall detection.** When a link that was acking stops acking, the log and `/api/status` record the frame counts and ack latency.
- **Pacing.** OrcPixels waits 0.25 s after each ack before starting the next transfer (`ble_min_frame_gap_s`). It waits longer while acks come back unusually slowly.
- **Deep reset.** After 3 failures in a row, every old client object is released. OrcPixels then checks that Windows really dropped the radio link before connecting again.
- **Windows-held link.** If the sign isn't advertising and Windows still reports it Connected, the UI says so and shows **Reset Bluetooth**. That button turns the PC's Bluetooth off and on. Settings > 30 s rule can do this automatically (`ble_radio_reset: auto`, at most every 30 min). The default is off.
- **Optional refresh.** `ble_refresh_after_frames` reconnects after N acked frames. The default is 0 (off).
- **Hang diagnostics.** If the server's event loop is blocked for 60 s, the log gets every thread's stack.

## 0.2.6 (2026-10-15)

### OrcSDR serial auto-detect for the FT8 screens
- With no FT8 serial port set, `auto` finds the OrcSDR itself: each Espressif USB serial port (VID 0x303A) is asked the read-only `FT8 STATUS` once, with DTR/RTS low so nothing resets. The port that answers is used until it stops answering, then the ports are scanned again (otherwise at most every 5 minutes, or at once when the port list changes). Other USB serial adapters and Bluetooth ports are never opened.
- No OrcSDR found, or its port held by another program: the screens show a set-up frame (**SET ORCSDR PORT** / **COM16 BUSY**) instead of `NO DATA RuntimeError`, and the Live tab shows "set up" instead of "error". Any Live source can raise `SetupNeeded` for the same frame.
- The FT8 snapshot now includes the serial port in use (`port`, "COM16 (auto)" when detected).

### Settings > OrcSDR connection
- New card in the Settings tab: source (Auto / USB serial / Network / Off), a COM port dropdown with friendly names (Espressif ports flagged "OrcSDR?", the port OrcSDR answered on flagged "OrcSDR") and a Refresh button, baud (default 115200), the OrcSDR IP / URL (shared with OrcSDR Live) and the FT8 home grid. Save takes effect right away: the FT8 screens poll again and forget the old auto-detected port.
- **Test connection** runs the read-only checks with the form's values before saving: `GET /api/ft8` on the network and/or one `FT8 STATUS` per USB port. It reports e.g. "USB OK: OrcSDR answered on COM16 (FT8 20m, 14.074 MHz, ready)", "COM16 busy: another app has it open" or "firmware has no /api/ft8 yet".
- The FT8 screens' **set up** badge in the Live tab, the Ham Radio category and the Live sources panel all link to the card. The set-up frame on the sign now reads SET ORCSDR PORT / SETTINGS > ORCSDR.

### Push API for other local apps
- `POST /api/push/status`, `/api/push/flash` and `/api/push/clear` let another program on this PC put a progress screen (step + bar) or a short done flash on the sign. It's native at 64x16 and 64x64 and adaptive at other sizes. See [docs/PUSH_API.md](docs/PUSH_API.md).
- It takes over like a live source and goes back to what the sign showed before when it ends. If you take the sign yourself, the pushing source stays muted until its run ends.
- It uses the legacy transport at 1 frame/s at most, and fast updates coalesce to the newest one. Statuses expire after `ttl_s`, so a crashed client never leaves the sign stuck.
- `GET /api/health` is a cheap up-check: 200 when the sign is connected, otherwise 503 with a reason.
- RSA Sandbox routes `/api/rsa/status`, `/api/rsa/flash` (green DONE or red FAIL) and `/api/rsa/clear`.
- Localhost only, unless LAN mode is on and a LAN token is set.

## 0.2.5 (2026-10-15)

### Fixed: "Update now" rolled back
- The update installer no longer races the app's shutdown: OrcPixels passes its process id (`/WAITPID`) and Setup waits for it to exit before checking for files in use. Setup also waits by name when an older OrcPixels (0.2.2 to 0.2.4) starts it.
- A browser opened from OrcPixels no longer inherits OrcPixels' DLL folder, so browser helpers stop loading `VCRUNTIME140.dll` from the install folder and blocking updates.
- Setup only treats OrcPixels' own programs as "in use". The shared Microsoft runtime DLLs are version-checked: an unchanged copy is skipped, and a newer one that's locked is replaced at the next restart.
- When an update fails, Setup starts the old version again, and the Updates card shows why, taken from the installer log. The previous attempt's log is kept as `update-install.prev.log`.

## 0.2.4 (2026-10-15)

### Free API live sources
- 31 new Live screens from free, keyless APIs (picked from the public-apis list), already sorted into categories and working with no setup:
  - **Weather:** world weather now, next 12 h, 7 days and UV (Open-Meteo, works anywhere).
  - **Space:** next launch countdown and upcoming launches (Launch Library 2), space news, people in space, asteroids this week (NASA), natural events near you (NASA EONET).
  - **Markets:** crypto Fear & Greed, Bitcoin fees and block height, US national debt.
  - **Ham Radio:** POTA spots, nearest POTA activators, POTA activity by band.
  - **Sports:** F1 next race, driver standings and last result.
  - **Time & Local:** next public holidays, bike share near home.
  - **Apps:** a service status board (GitHub, Cloudflare, Discord, OpenAI, Reddit, Claude).
  - **Games** (new category): new free-to-play games, Steam deals.
  - **Fun & Facts** (new category): dad joke, fun fact, quote of the day, advice, trivia, latest xkcd, on this day.
- Location sources use your home location, or the FT8 home grid. Units and holidays follow your country.
- **Settings > Free sources > Get more free sources** downloads the latest source catalog, which is plain data checked before use, and adds new screens without an app update.
- Services that take a key get a **Get free key** button and one paste field. NASA is the only one, and it is optional: NASA screens use the public demo key until you add your own.

## 0.2.3 (2026-10-14)

### RF / Signal presets
- New preset family **RF / Signal**: 10 animated concepts in a Midnight Synth palette (blue, violet and magenta on black), drawn for real LEDs.
- Every concept comes at both 64x16 and 64x64. Five are native strips (Fox hunt, Jamming storm, Modulation waveform, Transmitter beacon, Analog tuner) and five are native squares (Satellite uplink, Digital sync grid, Frequency hopping, Spectrum analyzer, APRS decode). Each has a hand-laid version at the other size.
- All loop seamlessly and fit the BLE upload budget. The APRS screen shows example data only (placeholder callsign N0CALL).
- Pick **RF / Signal** in the Presets family filter to find them.

### Updates
- This is the first release that installs through the in-app updater from 0.2.2.

## 0.2.2 (2026-10-14)

### Updates (OTA)
- The installed app checks GitHub Releases at startup and every 24 h. You can turn the check off, and there are stable and beta channels. It uses ETag caching and respects rate limits.
- When a newer version exists, the tray and the web UI show **Update available**. **Update now** downloads the installer, checks it against the release's `SHA256SUMS`, installs it silently and restarts OrcPixels. Your settings, displays, playlists and Library stay as they are.
- Source checkouts only show a `git pull` notice. See [docs/UPDATES.md](docs/UPDATES.md).
- 0.2.1 has no updater, so install 0.2.2 by hand once. Updates from 0.2.2 onward install through the app.

### Animated GIF import
- Each frame is decoded with its own timing, and the source shows the frame count, length and loop count. You can trim, change the speed (0.25x to 4x), fps and max frames, and pick a layout (adaptive / contain / crop).
- Seamless-loop fixes (ping-pong, crossfade).
- "Fit to the sign's limits" keeps BLE uploads within the 15 KB / 64-frame budget.
- "Save as preset" also keeps the original GIF in the Library under `imports/`. "+ playlist" adds it to the playlist editor.

### Adaptive layouts
- Scenes lay out for the panel they run on: aspect ratio sets the composition, pixel size sets the detail, and hardware topology sets the LED mapping.
- Five adaptive scenes, with Native / Adaptive / Scaled / Fallback compatibility ratings and a "Try the resolution" preview in the UI.
- Golden references keep the 64x16 and 64x64 output unchanged. See [docs/DESIGN.md](docs/DESIGN.md).

### Live sources by category
- Live sources now come from a plugin registry, grouped by category. The Live tab is collapsible and searchable, with a switch for each screen.
- New **Sports** screens (ESPN: 9 leagues, Live now, My teams).
- New **Entertainment** screens (TVMaze, iTunes charts, Wikipedia trending).
- All of them are adaptive at any panel size. See [docs/LIVE_SOURCES.md](docs/LIVE_SOURCES.md).

### Release
- The release workflow publishes `SHA256SUMS` next to the installer.

## 0.2.1 (2026-10-09)
- First Windows installer release: tray app, Library folder, per-user data in `%APPDATA%\OrcPixels`, opt-in LAN access.
- Fixes timing races in the test suite (0.2.0 was never released) and fixes the Add display form ignoring a profile's size.
