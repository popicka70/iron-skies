# Iron Skies — YouTube Channel Launch Kit

This directory holds the ready-to-upload YouTube channel branding assets, copy, playlist taxonomy, showcase production plan, and official OAuth2 upload workflow for **Iron Skies** (under your **Rum2Cajs** Google / YouTube account).

---

## 1. Quick 30-Second Channel Creation (YouTube Web UI)

YouTube Data API v3 does not support creating new channels or Brand Accounts programmatically, so create the channel once in your browser:

1. Sign in to [youtube.com/account](https://www.youtube.com/account) under your **Rum2Cajs** Google account.
2. Click **"Add or manage your channel(s)"** -> **"Create a channel"**.
3. Name the channel **Iron Skies** and claim a handle:
   - Primary preference: `@IronSkiesSim`
   - Fallbacks: `@IronSkiesFlightSim`, `@IronSkiesWW2`

---

## 2. Branding Assets (`YouTube Studio -> Customization -> Branding`)

All branding assets are generated deterministically by [`tools/textures/gen_youtube_branding.py`](../../../tools/textures/gen_youtube_branding.py) from project-original vector art (`iron-skies.svg`), `BlackOpsOne-Regular.ttf` (SIL OFL 1.1), and an unedited 4K in-game Iron Skies hero capture. Protected under [ADR-0015](../../adr/0015-open-code-protected-assets.md) / [`LICENSE-ASSETS.md`](../../../LICENSE-ASSETS.md).

| YouTube Studio Slot | File | Dimensions | File Size | Spec Cap | Notes |
| --- | --- | --- | ---: | ---: | --- |
| **Picture** | [`avatar-800x800.png`](avatar-800x800.png) | `800 x 800` PNG | `238 KB` | `<= 4 MB` | Official Gunsight Emblem centered on twilight navy gradient; brass bezel clears circular avatar crop cleanly. |
| **Banner image** | [`banner-2560x1440.jpg`](banner-2560x1440.jpg) | `2560 x 1440` JPEG | `900 KB` | `<= 6 MB` | Full-bleed 4K in-game backdrop with wordmark lockup centered inside the `1546 x 423` all-device safe zone. |
| **Video watermark** | [`watermark-150x150.png`](watermark-150x150.png) | `150 x 150` RGBA PNG | `26 KB` | `<= 1 MB` | Semi-transparent (`88%` alpha) emblem for bottom-right overlay (`Display time: Entire video`). |
| *Safe-zone check* | [`banner-safezone-preview.jpg`](banner-safezone-preview.jpg) | `1280 x 720` JPEG | `187 KB` | *Preview only* | Shows TV (`2560x1440`), Desktop (`2560x423`), and Mobile safe (`1546x423`) crop boxes — do not upload. |

Regenerate from a fresh 4K capture:

```bash
python3 tools/textures/gen_youtube_branding.py \
  --backdrop build/youtube-raw/hero-p51d-clear-4k.png \
  --backdrop-crop 0,440,2464,1826 --lockup-align left
```

---

## 3. Ready-to-Paste Channel Copy (`YouTube Studio -> Customization -> Basic info`)

### Channel Name & Handle

- **Name:** `Iron Skies`
- **Handle:** `@IronSkiesSim` *(or `@IronSkiesFlightSim` / `@IronSkiesWW2`)*

### Channel Description (About)

```text
Iron Skies — an open-code WW2 combat flight simulator for Linux and Windows, built on Godot 4.7 and .NET 10.

This is the official showcase and development channel featuring real-time 4K captures straight from the simulator:

• 26 Flyable WW2 Aircraft (RAF, USAAF & Luftwaffe) — blueprint-scored 4K PBR exteriors, motion-blur propellers, exhaust flames, wingtip vortices & zero-sample procedural engine sound
• 26/26 Hero 3D Cockpits — live 2K gauges, collimated reflector gunsights, sloped armoured-glass optics & historical RAF crimson / USAAF amber / Luftwaffe UV Schwarzlicht night lighting
• Deterministic 240 Hz 6-DOF Flight Model — MIL-F-8785C turn/stability tuning, asymmetric torque rigging, Dryden gusts, stall/spin dynamics & airframe/gear ground-contact physics
• 4,000+ km Europe & North Africa 1944 Theatre — flat or WGS84 round-Earth (--globe) world with Copernicus terrain, Sentinel-2 mosaics, 49 destructible 1944 structure regions, 297 authored landmarks, volumetric forests & rivers
• Dynamic Weather & Volumetric Clouds — 36 monthly ERA5 continental weather maps + drop-in presets with wind advection, storm walls & ground shadows
• Built for Sim Pilots — clean-room OpenTrack 6-DOF UDP head tracking, HOTAS/joystick binding, and authoritative multiplayer load-tested to 64 players

Source code is MIT-licensed; original art assets are protected under LICENSE-ASSETS.md.
Fly along, track releases, and read the architecture specs on GitHub!
```

### Channel Links (`Customization -> Basic info -> Links`)

1. **GitHub Repository:** `https://github.com/popicka70/iron-skies`
2. **Releases & Builds:** `https://github.com/popicka70/iron-skies/releases`
3. **Architecture & Specs:** `https://github.com/popicka70/iron-skies/tree/main/docs`

### Channel Keywords (`YouTube Studio -> Settings -> Channel -> Basic info -> Keywords`)

```text
Iron Skies, WW2 flight simulator, combat flight sim, open source flight simulator, Godot 4 flight simulator, 6-DOF aerodynamics, Spitfire Mk IX, P-51D Mustang, P-47D Thunderbolt, Bf 109 G-6, Fw 190, Me 262, B-17G, Europe 1944, round earth flight sim, volumetric clouds, OpenTrack 6DOF, Linux flight sim
```

---

## 4. Initial Playlist Structure

Create these six playlists in YouTube Studio so videos stay cleanly organized as development progresses:

| Playlist Title | Purpose & Description |
| --- | --- |
| **Devlogs & Milestones** | Major feature showcases, release announcements, performance milestones, and simulator evolution clips. |
| **4K Hero Cockpits & Night Lighting** | 4K walkthroughs of all 26 3D cockpits, collimated sights, armoured-glass optics, and RAF/USAAF/Luftwaffe night illumination. |
| **Flight Model, Landings & Stability** | 240 Hz 6-DOF aerodynamics demos: take-offs, crosswind landings, stalls, spins, and turn stability tuning. |
| **Europe & North Africa 1944 — Theatre & Landmarks** | Low-level flights over Paris, Prague, London, the Alps, Carpathians, and North Africa landmarks in flat and `--globe` modes. |
| **Volumetric Weather, Clouds & Atmosphere** | Real-time weather fronts, cloud bases/tops, storm shadows, dusk flare-lit airfields, and 1944 blackout towns. |
| **Air Combat, Bombers & Multiplayer** | Formation bombing runs, defensive gunners, destructible 1944 cities, and authoritative multiplayer sorties. |

---

## 5. Showcase Video #1 Blueprint ("World Premiere / Alpha Feature Tour")

- **Suggested Title:** `Iron Skies — 4K WW2 Combat Flight Simulator Showcase (6-DOF, 26 Cockpits, Europe & North Africa 1944)`
- **Target Duration:** `~70–90 s` (`6` segments of `10–15 s` at `3840x2160 @ 60 fps`)
- **Capture All 6 Clips with [`tools/capture_showcase_clip.sh`](../../../tools/capture_showcase_clip.sh):**

```bash
# Clip 1 — Bare-metal P-51D-25 over Normandy coast in clear-summer golden hour
./tools/capture_showcase_clip.sh --preset normandy-p51d --seconds 14 \
  --thumbnail build/youtube-clips/showcase-01-thumb.jpg

# Clip 2 — Spitfire LF Mk IX banking over Carpathians volumetric clouds
./tools/capture_showcase_clip.sh --preset carpathians-clouds --seconds 14

# Clip 3 — B-17G Flying Fortress past the Eiffel Tower, Les Invalides & Seine
./tools/capture_showcase_clip.sh --preset paris-b17g --seconds 14

# Clip 4 — Spitfire LF Mk IX daylight 3D cockpit over the Alps
./tools/capture_showcase_clip.sh --preset spitfire-cockpit-alps --seconds 12

# Clip 5 — Avro Lancaster B.I bombing destruction run over 1944 Caen (exterior only; only the Spitfire cockpit is promotion-ready)
./tools/capture_showcase_clip.sh --preset promo-caen-lancaster-bombing --seconds 20

# Clip 6 — He 111 H-16 in round-Earth --globe mode over Giza Pyramids & Nile
./tools/capture_showcase_clip.sh --preset giza-he111 --seconds 14
```

Concatenate the 6 MP4s cleanly when ready (`ffmpeg` concat demuxer on identical resolution/fps clips):

```bash
printf "file '%s'\n" \
  "$PWD/build/youtube-clips/normandy-p51d-3840x2160-60fps.mp4" \
  "$PWD/build/youtube-clips/carpathians-clouds-3840x2160-60fps.mp4" \
  "$PWD/build/youtube-clips/paris-b17g-3840x2160-60fps.mp4" \
  "$PWD/build/youtube-clips/spitfire-cockpit-alps-3840x2160-60fps.mp4" \
  "$PWD/build/youtube-clips/promo-caen-lancaster-bombing-3840x2160-60fps.mp4" \
  "$PWD/build/youtube-clips/giza-he111-3840x2160-60fps.mp4" \
  > build/youtube-clips/showcase-01.txt
ffmpeg -y -f concat -safe 0 -i build/youtube-clips/showcase-01.txt -c copy \
  -movflags +faststart build/youtube-clips/iron-skies-showcase-01-4k60.mp4
```

- **Suggested Video #1 Description:**

```text
First look at Iron Skies — an open-code WW2 combat flight simulator built for Linux and Windows on Godot 4.7 and .NET 10.

All footage is captured directly in-engine at 4K (3840x2160) 60 fps.

Chapters:
00:00 P-51D-25 Mustang — Normandy Coast (Golden Hour)
00:14 Spitfire LF Mk IX — Carpathians & Volumetric Cloud Decks
00:28 B-17G Flying Fortress — 1944 Paris & Authored Landmarks
00:42 Spitfire Hero 3D Cockpit — Alpine Flight & Live 2K Gauges
00:54 Avro Lancaster B.I — 1944 Caen Bombing & Building Destruction
01:14 He 111 H-16 — Round-Earth WGS84 Mode over Giza & Nile Valley

Key features in the current build:
• 26 flyable WW2 aircraft with blueprint-scored 4K PBR exteriors & hero 3D cockpits
• Zero-allocation deterministic 240 Hz 6-DOF aerodynamics & asymmetric torque rigging
• 4,000+ km Europe & North Africa theatre with 49 1944 structure regions & 297 landmarks
• Drop-in ERA5 continental weather presets, volumetric clouds & ground shadows
• Clean-room OpenTrack 6-DOF UDP head tracking & 64-player authoritative multiplayer

Source code & docs: https://github.com/popicka70/iron-skies
```

- **Suggested Tags:** `Iron Skies,WW2 flight simulator,combat flight sim,Godot 4,6-DOF flight model,P-51D Mustang,Spitfire Mk IX,B-17G,Lancaster B.I,He 111,Europe 1944,North Africa 1944,volumetric clouds,Linux gaming,open source`

> **Cockpit policy for promotions:** Only the **Spitfire LF Mk IX (`spitfire-mk9`)** hero 3D cockpit is approved for promotional videos. Do **not** showcase other aircraft cockpits in channel trailers or shorts.

---

## 6. Promotional Shorts Series — Batch 1 (8 Ready-to-Upload 1080p60 Clips)

Eight curated promotional shorts (`1920x1080 @ 60 fps`, AV1 + AAC, `16–20 s`) live under `build/youtube-clips/` with matching `1280x720` thumbnails, covering European & North African capitals, landmarks, mountain ranges, Mediterranean islands, the Spitfire hero cockpit, and 1944 city bombing destruction:

| Preset / Video File | Aircraft & Camera | Theatre / Altitude / Weather | Suggested YouTube Title (`<= 100` chars) & Playlist |
| --- | --- | --- | --- |
| `promo-paris-p38j-1080p60.mp4` | P-38J Lightning · Swaying + orbiting chase | Paris (`380 m`, golden hour, `clear-summer`) | `P-38J Lightning Low Over 1944 Paris — Eiffel Tower & Seine \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-prague-me262-1080p60.mp4` | Me 262 A-1a · Fixed-position spectator pan | Prague (`340 m`, morning, `09-indian-summer-morning-mist`) | `Me 262 Jet Sweeping Past Prague Castle & Vltava River \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-rome-p51d-1080p60.mp4` | P-51D-25 Mustang · Swaying + orbiting chase | Rome (`420 m`, late afternoon, `08-mediterranean-meltemi-high`) | `P-51D Mustang Over 1944 Rome — Colosseum, Vittoriano & Tiber \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-alps-spitfire-cockpit-1080p60.mp4` | Spitfire LF Mk IX · Hero 3D cockpit | Alps (`3,350 m`, crisp spring sun, `03-continental-spring-high`) | `Spitfire Mk IX Hero 3D Cockpit Over the Snow-Capped Alps \| Iron Skies` *(4K Hero Cockpits)* |
| `promo-tatras-fw190d-1080p60.mp4` | Fw 190 D-9 · Swaying + orbiting chase | High Tatras (`2,850 m`, dusk storm, `08-rhine-elba-thunderstorms`) | `Fw 190 D-9 Through High Tatras Volumetric Thunderstorms \| Iron Skies` *(Volumetric Weather)* |
| `promo-malta-mosquito-1080p60.mp4` | Mosquito FB Mk VI · Fixed-position coastal pass | Malta (`190 m`, midday, `04-azores-ridge-fair`) | `Mosquito FB Mk VI Skimming Valletta & Grand Harbour, Malta \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-giza-b17g-1080p60.mp4` | B-17G Flying Fortress · `--globe` swaying orbit | Giza, Egypt (`380 m`, sunset, `desert-clear`) | `B-17G Over Giza Pyramids in Round-Earth WGS84 Mode \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-caen-lancaster-bombing-1080p60.mp4` | Lancaster B.I · Fixed-position bomb-tracking pan | Caen (`260 m`, daylight, `breezy`, `cookie+12x500lb`) | `Lancaster 4,000 lb Cookie Bombing 1944 Caen — Live Destruction \| Iron Skies` *(Air Combat, Bombers & Multiplayer)* |

Re-render any short at `1080p60` or `4K60`:

```bash
./tools/capture_showcase_clip.sh --preset promo-caen-lancaster-bombing \
  --resolution 1920x1080 --fps 60 --seconds 20 \
  --out build/youtube-clips/promo-caen-lancaster-bombing-1080p60.mp4 \
  --thumbnail build/youtube-clips/promo-caen-lancaster-bombing-thumb.jpg
```

Upload each short as `private` first via `tools/youtube_upload.py` (swap `--video`, `--thumbnail`, and `--title` per row above):

```bash
python3 tools/youtube_upload.py \
  --video build/youtube-clips/promo-paris-p38j-1080p60.mp4 \
  --thumbnail build/youtube-clips/promo-paris-p38j-thumb.jpg \
  --title "P-38J Lightning Low Over 1944 Paris — Eiffel Tower & Seine | Iron Skies" \
  --description "Real-time 1080p60 in-engine capture from Iron Skies (Godot 4.7 + .NET 10): P-38J-25-LO Lightning skimming 1944 Paris past the Eiffel Tower, Les Invalides, and the Seine at golden hour. Source code: https://github.com/popicka70/iron-skies" \
  --tags "Iron Skies,WW2 flight simulator,P-38J Lightning,Paris 1944,Godot 4,6-DOF,open source" \
  --privacy private
```

---

## 7. High-Altitude Overhead City Shorts — Batch 2 (8 Ready-to-Upload 1080p60 Clips)

Eight curated high-altitude overhead shorts (`1920x1080 @ 60 fps`, AV1 + AAC, `18 s`) live under `build/youtube-clips/` with matching `1280x720` thumbnails. Every shot frames the aircraft from **above** (`42°` oblique to `78°` near-vertical recon) across `950 m` to `4,200 m` altitude, showcasing European cities, rivers, lagoons, and coastlines from a high-altitude perspective:

| Preset / Video File | Aircraft & Overhead Angle | City / Altitude / Weather | Suggested YouTube Title (`<= 100` chars) & Playlist |
| --- | --- | --- | --- |
| `promo-hi-venice-b24j-1080p60.mp4` | B-24J Liberator · Steep `64°` overhead swaying orbit | Venice (`1,350 m`, `08-mediterranean-meltemi-high`) | `B-24J Liberator High Above 1944 Venice — Lagoon & Grand Canal \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-hi-berlin-ar234-1080p60.mp4` | Ar 234 B-2 · `56°` overhead swaying orbit | Berlin (`2,500 m`, `03-continental-spring-high`) | `Ar 234 B-2 Jet High Over 1944 Berlin — Tiergarten & Spree \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-hi-athens-p47d-1080p60.mp4` | P-47D-25 Thunderbolt · `44°` oblique overhead (`--globe`) | Athens (`1,150 m`, `04-azores-ridge-fair`) | `P-47D Thunderbolt Above Athens & Acropolis in Globe Mode \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-hi-vienna-halifax-1080p60.mp4` | Halifax B.III · `50°` overhead swaying orbit | Vienna (`2,100 m`, `09-indian-summer-morning-mist`) | `Halifax B.III Overhead 1944 Vienna — Ringstraße & Danube \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-hi-dresden-he111-1080p60.mp4` | He 111 H-16 · Steep `66°` overhead swaying orbit | Dresden (`3,300 m`, `04-azores-ridge-fair`) | `He 111 H-16 High Altitude Above 1944 Dresden & Elbe Bend \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-hi-edinburgh-spitfire14-1080p60.mp4` | Spitfire Mk XIVe · `42°` oblique overhead chase | Edinburgh (`1,650 m`, `clear-summer`) | `Spitfire Mk XIVe Oblique Overhead — Edinburgh & Firth of Forth \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-hi-cologne-ju88-1080p60.mp4` | Ju 88 A-4 · Steady `54°` constant-position overhead chase | Cologne (`950 m`, `breezy`) | `Ju 88 A-4 Overhead 1944 Cologne — Cathedral & Rhine River \| Iron Skies` *(Theatre & Landmarks)* |
| `promo-hi-marseille-tempest-1080p60.mp4` | Tempest V · `78°` near-vertical overhead recon | Marseille (`4,200 m`, `07-heatwave-continental-dome`) | `Tempest V Recon Overhead at 4,200 m — Marseille & Mediterranean \| Iron Skies` *(Theatre & Landmarks)* |

Re-render any Batch 2 high-altitude clip at `1080p60` or `4K60`:

```bash
./tools/capture_showcase_clip.sh --preset promo-hi-venice-b24j \
  --resolution 1920x1080 --fps 60 --seconds 18 \
  --out build/youtube-clips/promo-hi-venice-b24j-1080p60.mp4 \
  --thumbnail build/youtube-clips/promo-hi-venice-b24j-thumb.jpg
```

Upload via `tools/youtube_upload.py` (swap `--video`, `--thumbnail`, and `--title` per row above):

```bash
python3 tools/youtube_upload.py \
  --video build/youtube-clips/promo-hi-venice-b24j-1080p60.mp4 \
  --thumbnail build/youtube-clips/promo-hi-venice-b24j-thumb.jpg \
  --title "B-24J Liberator High Above 1944 Venice — Lagoon & Grand Canal | Iron Skies" \
  --description "Real-time 1080p60 in-engine capture from Iron Skies (Godot 4.7 + .NET 10): Consolidated B-24J Liberator at 1,350 m viewed from above over 1944 Venice, the Grand Canal, Doge's Palace, and the Venetian Lagoon. Source code: https://github.com/popicka70/iron-skies" \
  --tags "Iron Skies,WW2 flight simulator,B-24J Liberator,Venice 1944,Godot 4,6-DOF,open source" \
  --privacy private
```

---

## 7b. Dam Breach Flooding & Bridge Collapse Shorts — Batch 3 (2 Ready-to-Upload 1080p60 Clips)

Two curated destruction shorts (`1920x1080 @ 60 fps`, AV1 + AAC) live under `build/youtube-clips/` with matching `1280x720` thumbnails, showcasing Spec 0040 multi-section bridge/dam destruction, delayed hydrostatic followup partial dam collapse, parabolic breach waterfalls, and downstream valley flooding:

| Preset / Video File | Aircraft & Camera | Theatre / Target / Weather | Suggested YouTube Title (`<= 100` chars) & Playlist |
| --- | --- | --- | --- |
| `promo-dam-breach-flood-1080p60.mp4` | Lancaster B.I (`14x1000lb`) · Fixed-position bomb-track + valley flood pan | Barrage de Vezins, Normandy (`180 m`, `clear-summer`, `19°` sun) | `Lancaster Breaching a Dam — Partial Collapse & Valley Flooding \| Iron Skies` *(Air Combat, Bombers & Multiplayer)* |
| `promo-bridge-collapse-1080p60.mp4` | B-26B Marauder (`2x2000lb-bay`) · Fixed-position riverside bomb-track | Ludendorff Bridge, Remagen (`195 m`, `clear-summer`, `19°` sun) | `B-26B Marauder Collapsing the Remagen Rhine Bridge Span \| Iron Skies` *(Air Combat, Bombers & Multiplayer)* |

Re-render either Batch 3 clip at `1080p60` or `4K60`:

```bash
./tools/capture_showcase_clip.sh --preset promo-dam-breach-flood \
  --resolution 1920x1080 --fps 60 --seconds 24 \
  --out build/youtube-clips/promo-dam-breach-flood-1080p60.mp4 \
  --thumbnail build/youtube-clips/promo-dam-breach-flood-thumb.jpg

./tools/capture_showcase_clip.sh --preset promo-bridge-collapse \
  --resolution 1920x1080 --fps 60 --seconds 18 \
  --out build/youtube-clips/promo-bridge-collapse-1080p60.mp4 \
  --thumbnail build/youtube-clips/promo-bridge-collapse-thumb.jpg
```

Fly both bombing runs interactively yourself:

```bash
# Dam bombing & breach flooding (Barrage de Vezins, Lancaster B.I)
./tools/launch.sh --air-start --theatre europe-1944 --aircraft lancaster-b1 --loadout 14x1000lb \
  --weather clear-summer --bandits 0 --wingmen 0 --spawn-east -61223 --spawn-north -73950 \
  --altitude 180 --heading 0 --sun-elevation 19

# Bridge bombing & span collapse (Ludendorff Bridge, Remagen, B-26B Marauder)
./tools/launch.sh --air-start --theatre europe-1944 --aircraft b26b --loadout 2x2000lb-bay \
  --weather clear-summer --bandits 0 --wingmen 0 --spawn-east 532247 --spawn-north 197806 \
  --altitude 195 --heading 70 --sun-elevation 19
```

---

## 8. Official CLI Upload Setup (Google Cloud OAuth2)

[`tools/youtube_upload.py`](../../../tools/youtube_upload.py) uses Google's official OAuth 2.0 Installed App loopback flow (`PKCE S256`) and YouTube Data API v3 Resumable Upload. **Secrets and tokens must always live outside the git repository** (the script hard-rejects any path inside the repo).

### One-Time Credential Setup

1. Open [console.cloud.google.com](https://console.cloud.google.com) under your Google account and create/select a project (e.g. `Iron Skies YouTube`).
2. Enable **YouTube Data API v3** (*APIs & Services -> Library -> YouTube Data API v3 -> Enable*).
3. Configure **OAuth consent screen** (*External* -> add your **Rum2Cajs** Gmail under *Test users* while in Testing mode so you don't need public Google app verification for personal/devlog uploads).
4. Create credentials: **APIs & Services -> Credentials -> Create Credentials -> OAuth client ID -> Desktop app** (name it `Iron Skies CLI Uploader`), then download the JSON.
5. Save the file outside git with restricted permissions:

```bash
mkdir -p ~/.config/iron-skies/youtube
mv ~/Downloads/client_secret_*.json ~/.config/iron-skies/youtube/client_secrets.json
chmod 600 ~/.config/iron-skies/youtube/client_secrets.json
```

### Verify & Upload (`private` first!)

```bash
# 1. Authenticate in browser (select your "Iron Skies" Brand Account channel when prompted!)
python3 tools/youtube_upload.py --check-auth

# 2. List playlists on the authenticated channel
python3 tools/youtube_upload.py --list-playlists

# 3. Validate metadata offline before uploading
python3 tools/youtube_upload.py \
  --video build/youtube-clips/iron-skies-showcase-01-4k60.mp4 \
  --title "Iron Skies — 4K WW2 Combat Flight Simulator Showcase" \
  --description "Captured directly in-engine at 4K 60fps." \
  --tags "Iron Skies,WW2 flight simulator,Godot 4,6-DOF,Linux gaming" \
  --thumbnail build/youtube-clips/showcase-01-thumb.jpg \
  --privacy private --dry-run

# 4. Upload as private, inspect in YouTube Studio, then flip to public when happy
python3 tools/youtube_upload.py \
  --video build/youtube-clips/iron-skies-showcase-01-4k60.mp4 \
  --title "Iron Skies — 4K WW2 Combat Flight Simulator Showcase" \
  --description "Captured directly in-engine at 4K 60fps." \
  --tags "Iron Skies,WW2 flight simulator,Godot 4,6-DOF,Linux gaming" \
  --thumbnail build/youtube-clips/showcase-01-thumb.jpg \
  --privacy private
```
