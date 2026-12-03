# Kerala Bus Simulator - God's Own Roads (v4.5)
A game by **dmk.exe**.

## Install
Copy the APK to the phone and open it. It installs over earlier versions and keeps progress.
`KeralaBusSimulator-browser.html` is the same game for any desktop or mobile browser (without LAN).

## LAN multiplayer
Every driver is asked for a name (letters and numbers, 2 to 14) on first start; tap the name on the home
screen to change it. Connect all phones to one Wi-Fi network, or to one phone's hotspot. One driver taps
**LAN > Make Server** and picks any route or long journey; up to 7 others tap **LAN > Join**. If the server is
not listed, type the address shown on the host's screen. All phones need the same game version.
Some public or guest Wi-Fi networks stop phones talking to each other: use a hotspot there.
Each phone runs its own traffic and passengers; players, weather, time and signals are shared.

## The roads
36 routes and 8 long journeys. At junctions the route turns off while one or two other roads (closed further
on) lead the wrong way. Mountain routes climb through numbered hairpins, widened and walled, to high summits.
Long journeys are saved at every stop you serve: choose Resume on the Long Distance screen to carry on.

## Real places (GPS)
Every stop has an approximate real position and height above sea level (`src/geo.js`, rounded to about a
kilometre, from memory, not surveyed). The roads themselves are scaled down to a few kilometres, but:
- stops are spaced by the real distances between the towns (eased so none are crowded),
- the map's N arrow points the real compass way, and the map shows the real altitude,
- bus-stop boards show the height above sea level; kilometre stones count down the real kilometres left,
- each route card shows a small map of Kerala with the route on it, the real road length and the highest point.

## Bus physics
Rear-axle style turning (the front swings wide, the tail cuts in), a passenger load that slows the bus and
makes it lean, thin air costing engine power at height, descents where the bus runs away unless held by a low
gear and the brakes, brakes that fade when they get hot, grip that drops on grass and wet roads, and
potholes on village, forest, tea and ghat roads. The "Turning angle" slider sets how far the wheel turns.

## Map
Beside the speedometer, and on the dashboard in cockpit view. Tap it to zoom: close, far or whole route.

## Cockpit view
Press the camera button. Drag the screen to look left, right, up, down and behind. The seat button opens
arrows that move the driver's head left/right, up/down and forward/back.

## Phones with 2 to 4 GB of memory
Leave Settings > Display > Graphics on **Auto**: it reads the phone class, draws fewer pixels and less
scenery on weaker phones, and lowers detail further (then 30 frames per second) if driving is still slow.
If it is not smooth enough, choose **Lite** and restart the app. Needs Android 7 or newer.

## Owner tools (admin panel)
Settings > Credits > **Admin** (bottom corner), or Pause > Admin tools during a trip once logged in.
Log in with the owner's username and password. Both can be changed under Admin > Data. Only a salted hash
of the password is stored inside the app. This keeps casual players out, but it is not strong security:
anyone able to edit the app's files can get around it.

* Cheats: god mode, endless fuel, turbo, ghost bus, mega horn, debug readout
* Player: money, experience, unlock buses, routes, upgrades and stars
* Trip: jump to a stop, time, weather, traffic, drop objects, refuel, finish the route
* Physics: gravity, bounciness, suspension softness, tyre grip
* Data: view, copy and edit the whole save

The default login for new installs is ADMIN_LOGIN in `src/admin.js`.

## Project structure
    src/engine.js      maths, mesh builder, renderer, shaders, pixel font
    src/models.js      buildings, trees, boats, landmarks, people
    src/buses.js       bus catalogue, paint colours, number plates, vehicle models
    src/physics.js     springs, knockable objects, particles
    src/geo.js         real GPS positions and heights of every stop, the outline of Kerala
    src/world.js       ROUTE DATA, road layout (bends, hairpins, climbs), terrain, streaming
    src/driving.js     bus physics, gears, fuel, collisions, suspension
    src/traffic.js     traffic AI
    src/lan.js         LAN protocol, shared trip, other players
    src/lanui.js       name entry, LAN menus, lobby, results
    src/minimap.js     map beside the speedometer and on the dashboard
    src/android/       Java: web view and the LAN sockets
    tools/             build, APK signing, tests (tools/lan, roads.test.js, features.js ...)
    src/passengers.js  boarding, seating, alighting
    src/save.js        money, ranks, upgrades, journey saves, save repair, HUD part list
    src/game.js        rules, weather, cameras, rendering
    src/admin.js       owner tools
    src/hudedit.js     HUD customiser
    src/ui.js          menus, loading screen, keyboard, HUD, steering wheel, input, credits
    src/audio.js       synthesised sound
    src/logo.svg       logo, drawn by tools/logo.py
    src/index.html     layout and styles

## Build (Python 3 with Pillow and cryptography)
    python3 tools/build.py        # dist/index.html
    python3 tools/apk.py          # dist/KeralaBusSimulator.apk
    python3 tools/verify_apk.py dist/KeralaBusSimulator.apk

Before shipping an update raise VERSION_CODE in tools/apk.py. Updates install over the old app only if
signed with the same key. **Keep the signing/ folder private and backed up**: whoever has it can sign
updates to your app, and without it you cannot update installed copies.

## Tests (Node with Playwright)
    ADMIN_PASS=your_password node tools/features.js   # menus, controls, roads, journeys, admin
    node tools/autoplay.js [quick|long|buses|id]  # test driver over routes, journeys or all buses
    node tools/metrics.js                         # traffic behaviour and performance
    node tools/perf.js [index.html] [GB]          # memory and speed on an emulated budget phone
    node tools/stress.js [old/index.html]         # random input, broken saves, recovery, leaks
    node tools/layout.js [outdir]                 # every screen at seven sizes
    node tools/touch.js                           # multi-finger controls
    node tools/keypad.test.js                     # the on-screen keyboard: speed, gap taps, shift
    node tools/roads.test.js                      # junctions, side roads, barriers, reversing out
    node tools/lan/transport.test.js              # the shipped DEX network code over real sockets (needs Java)
    node tools/lan/e2e.test.js                    # several browser "phones" playing together

## Customise
* New route: add an entry to ROUTES in src/world.js. `segs` lists the stretches as [type, metres, climb];
  for type `ghat` the number is the count of hairpins. Give it a colour in THEMES in src/ui.js.
* New long journey: add to LONG_ROUTES in src/world.js.
* New bus: add an entry to BUSES in src/buses.js.
* New paint colour: add to PAINTS in src/buses.js.

## Keyboard (desktop)
Arrows/WASD drive, Enter or O door, H horn, Q/E indicators, X hazard, L lights, C camera,
R reverse, F drive, N neutral, +/- gears, G refuel, Esc pause.
