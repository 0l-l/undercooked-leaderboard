# Undercooked Leaderboard

A TV leaderboard for the Undercooked festival booth. Four boards (1, 2, 3 and 4 players), ranked by dishes served, styled after the game's chalkboard menus.

## How it works

1. **The game reports the round.** When a round ends, `LeaderboardReporter.cs` (in the Unity project) sends the dish count to the leaderboard server. Nothing changes in the game's screens or controls.
2. **Players sign up.** They scan the **QR code on the TV** with their phone (or use the sign-up station). The newest round is already selected. They tap 1–4 players, type a name, and press **Save my score**.
3. **The TV updates.** The board refreshes every 3 seconds. New scores glow and show **NEW**. A banner tells guests when a round is waiting for a name.

## Festival-day setup (Windows)

1. Install Python 3 if the PC doesn't have it (python.org, tick "Add to PATH").
2. Double-click **`start-leaderboard.bat`**. It starts the server and opens the TV board, `http://localhost:8000/`. Drag that tab to the **TV** and press **F** for fullscreen. Guests sign up by scanning the QR code on it. (Optional sign-up station for guests without a phone: open `http://localhost:8000/add.html` on a laptop or tablet.)
3. Start the Undercooked build as usual. Keep the black "Undercooked leaderboard" window open.

**QR code / phones:** the start script runs the server with `--lan`. The TV then shows a QR code for the sign-up page, and the server window prints the same address (`Phones (QR): http://192.168.x.x:8000/add.html`).

- Phones must be on the **same Wi-Fi as the game PC**. Some campus networks block phones from reaching other computers; if scanning doesn't load the page, run the PC and the guests' phones on a phone hotspot or a small travel router instead.
- Windows may ask to allow Python through the firewall: allow it.
- If the QR shows the wrong address (VPN, two network adapters), start the server with `python server.py --signup-url http://<correct-ip>:8000/add.html`.
- The QR code is drawn in the browser with a bundled library (`public/qrcode.js`), so it works without internet.

## TV keys

| Key | Does |
|---|---|
| F | Fullscreen on/off |
| A | Open the sign-up page |
| E | Edit mode: × buttons to delete a score (only on the server PC) |

## Unity side

`unity/LeaderboardReporter.cs` → copy to `Assets/Scripts/Gameplay/` (already done on the booth PC; `p4 add` it).

- Adds itself to the `KitchenGame` object at startup, no scene or prefab edit.
- Reports when the session reaches the **Results** screen, once per round. Versus maps send one entry per team (with the team name). Rounds with 0 dishes are skipped.
- If the server isn't running, rounds wait and retry every 10 s, so nothing is lost if you start the server late.
- Every round is also saved to `leaderboard-rounds.csv` in `Application.persistentDataPath` (`%USERPROFILE%\AppData\LocalLow\<company>\<product>\`) as a backup.
- Default server: `http://127.0.0.1:8000` (Unity allows plain http to localhost). Game on a different PC? Launch it with `Undercooked.exe -leaderboard http://<server-ip>:8000` and set **Player Settings → Allow downloads over HTTP → Always allowed**.

## Data

- Scores: `data/scores.json`. Reported rounds: `data/rounds.json`. Both are written after every change and are git-ignored.
- Spreadsheet export: `http://localhost:8000/api/export.csv`.
- Fresh board for the festival: stop the server and delete the `data` folder.

## Editing the look

- Colors, fonts, sizes, animation timings: the `EDIT ME: theme` block at the top of `public/style.css`.
- Rows per board, refresh speed, how long "NEW" lasts: `EDIT ME: settings` at the top of `public/app.js`.
- Art and fonts are copied from the Unity project (`Assets/Sprites/Ingredients`, `Assets/UI/Fonts`).

## Without the server

Opening `public/index.html` directly, or hosting it on GitHub Pages, runs in **demo mode**: scores save in that browser only and the game can't report rounds. Fine for showing the design; use `server.py` at the festival.

## Files

```
server.py                 Python 3 server, standard library only
start-leaderboard.bat     double-click launcher for Windows
public/index.html         TV board
public/add.html           sign-up page
public/app.js             shared code + settings
public/qrcode.js          offline QR code generator (MIT, Kazuhiko Arase)
public/style.css          theme
unity/LeaderboardReporter.cs
```
