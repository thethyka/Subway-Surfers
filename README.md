# 🕹️ Play Subway Surfers With Your Body

Use your laptop's webcam to play endless runner games like **Subway Surfers** in your browser: step or lean to switch lanes,
jump to jump, crouch to roll. No keyboard needed. There's a **2-player mode** too: two people, one webcam, two games
side by side.

<p align="center">
  <img src="./media/subway_surfers-ezgif.com-optimize.gif" width="48%" />
  <img src="./media/templerun.gif" width="48%" />
</p>

It uses [MediaPipe Pose](https://developers.google.com/mediapipe) to track your body and turns your moves into
arrow-key presses for the game. This project only controls the game: you play the official game in your own browser.

---

## 🚀 Quick start (macOS)

1. **Download this project:** click the green **Code** button → **Download ZIP** and unzip it, or:
   ```bash
   git clone https://github.com/thethyka/Subway-Surfers.git
   ```
2. **Double-click `play.command`** (1 player) or **`play2p.command`** (2 players).
   - If macOS says it "can't be opened because it is from an unidentified developer", **right-click → Open → Open**.
   - The first run sets everything up automatically. That takes a minute or two.
   - You need **Python 3.9 – 3.12** ([download 3.12](https://www.python.org/downloads/)), or
     [uv](https://docs.astral.sh/uv/), which gets the right Python by itself. The launcher tells you if neither is found.
3. **Allow the permission pop-ups** for **Terminal** (one time only):
   - **Camera**: so it can see you.
   - **Accessibility** (1-player mode only): so it can press the arrow keys for you.
     Go to *System Settings → Privacy & Security → Accessibility* and turn on **Terminal**.
   - After changing a permission, **quit Terminal (⌘Q)** and double-click the launcher again.

To quit, press **Esc** or **Q** in the camera preview window.

---

## 🧍 1-player mode: `play.command`

1. Open Subway Surfers in your browser (e.g. on [Poki](https://poki.com/en/g/subway-surfers)).
   Make the window **big and centred**.
2. Double-click **`play.command`**. A small camera preview appears in the top-right corner.
3. Stand back (about 1.5–2 m) until white dots appear on your body.

| Do this | Game does |
|---|---|
| 🙏 **Put your palms together** in front of your chest | Starts: clicks the middle of the screen and remembers your standing height |
| ⬅️➡️ **Step left / right** of the white centre line | Switches lane |
| ⬆️ **Jump** | Jumps |
| ⬇️ **Crouch** | Rolls |
| 🙌 **Both hands above your head** (~½ s) | Presses **Space** to restart after a crash |

---

## 👥 2-player mode: `play2p.command`

Double-click **`play2p.command`**. It opens **two game windows**: the left one for **Player 1** and the right one for
**Player 2**. Each player's moves only go to their own window, so you never have to click between them, and this mode
doesn't need the Accessibility permission. It uses your Google Chrome, or downloads a browser if you don't have Chrome.

The webcam picture is **split down the middle**. It works like a mirror: **Player 1 stands on the left, Player 2 on the
right**. You need a bit of room, roughly 2.5 m back from the laptop.

| Do this | Game does |
|---|---|
| 🙌 **Both hands above your head** (~½ s) | **Space** in **your** game (start / restart) |
| 🙆 **T-pose**: both arms straight out to the sides (~½ s) | **Space** in **both** games. Either player can do it |
| ↖️↗️ **Lean left / right** | Moves **one** lane. Straighten up before leaning again (lean → straighten → lean = two lanes) |
| ⬆️ **Jump** | Jumps |
| ⬇️ **Crouch** | Rolls |

The first time, each window may show a cookie or ad pop-up. Click it away once; each window remembers.

**Got an iPhone?** You can use it as Player 2's camera (Continuity Camera), so you each get your own camera:
```bash
P2_CAMERA_INDEX=1 ./play2p.command
```

---

## 🛠️ Troubleshooting

| Problem | Fix |
|---|---|
| Preview window is **black** | It tries every camera and picks one that shows a picture. To force one: `CAMERA_INDEX=1 ./play.command` |
| "Could not open the webcam" | Turn on Terminal in *System Settings → Privacy & Security → Camera*, then quit Terminal (⌘Q) and retry |
| You're tracked but the **game doesn't move** (1P) | Turn on Terminal in *Privacy & Security → Accessibility*, quit Terminal (⌘Q), retry. Click the game window if it isn't in front |
| "NOT SEEN" / no dots on your body | Step back so your head, shoulders, hands **and hips** are in view; turn on more light |
| Jumps or crouches trigger by themselves | Raise `JUMP_THRESHOLD` / `CROUCH_THRESHOLD` at the top of the script |
| Leans don't register (2P) | Watch the lean number in the preview while leaning; lower `LEAN_TRIGGER` in `twoPlayer.py` |
| T-pose doesn't register (2P) | Stretch your arms out fully, or lower `TPOSE_SPAN` in `twoPlayer.py` |
| Feels laggy (2P) | Set `MODEL_COMPLEXITY = 0` in `twoPlayer.py` (faster, a bit less accurate) |

All the tuning knobs are at the top of `subwaySurfers.py` (1P) and `twoPlayer.py` (2P), with comments.

---

## 🪟 Windows / 🐧 Linux

The launchers are for macOS, but the scripts are plain Python. With Python 3.9–3.12 installed:

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate        Linux:  source .venv/bin/activate
pip install -r requirements.txt
python subwaySurfers.py      # 1 player
python twoPlayer.py          # 2 players (run `python -m playwright install chromium` first if you don't have Chrome)
```
*(Only tested on macOS so far. Reports and fixes for other systems are welcome!)*

---

## ⚙️ How it works

- **Tracking:** MediaPipe Pose finds 33 body points (shoulders, wrists, hips...) in every webcam frame.
- **1 player:** your shoulders' position relative to the centre line → lane; shoulder height compared to your
  calibrated standing height → jump / crouch. Keys are sent with PyAutoGUI to whatever window is in front.
- **2 players:** each half of the picture gets its own tracker. The tilt of your shoulders over your hips → lean.
  Keys go straight into each player's own browser window through Playwright, which is why it works without switching windows.

## 📁 Files

```
├── play.command      # 1-player launcher (macOS, double-click)
├── play2p.command    # 2-player launcher (macOS, double-click)
├── setup.sh          # One-time setup used by both launchers
├── subwaySurfers.py  # 1-player mode
├── twoPlayer.py      # 2-player mode
├── requirements.txt  # Python dependencies
└── media/            # Demo GIFs
```

## 🙌 Credits

- Forked from [AppajiDheeraj/Subway-Surfers](https://github.com/AppajiDheeraj/Subway-Surfers), the original pose-detection
  controller. This fork adds macOS setup and fixes, a restart gesture, and 2-player mode.
- Built with [MediaPipe](https://github.com/google-ai-edge/mediapipe), [OpenCV](https://opencv.org/),
  [PyAutoGUI](https://github.com/asweigart/pyautogui) and [Playwright](https://playwright.dev/python/).
- Not affiliated with the makers of Subway Surfers or Temple Run. You play their official games; this just presses the keys.
