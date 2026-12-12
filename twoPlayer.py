'''
Two-player pose-controlled endless runner.

Each player gets their own browser window (left = Player 1, right = Player 2), driven through Playwright, so key
presses go straight to the right window even though only one window can be "in front" on macOS. Both players are
tracked by one webcam split down the middle (or, optionally, by a second camera such as an iPhone via Continuity
Camera: set P2_CAMERA_INDEX).

Controls (per player, in your own half of the camera picture):
    Both hands above your head (~0.5s) -> Space in YOUR window (start / restart), calibrates your standing height
    T-pose: arms straight out (~0.5s)  -> Space in BOTH windows (either player can do it)
    Lean left / lean right             -> one left / right arrow press; straighten up before leaning again
    Jump / crouch                      -> up / down arrow
    Esc or q in the preview window     -> quit

The single-player script (subwaySurfers.py) is independent of this file.
'''
import os
import sys
import queue
import threading
from math import hypot
from time import time

import cv2
import mediapipe as mp

# ---------------------------------------------------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------------------------------------------------
GAME_URL = os.environ.get('GAME_URL', 'https://poki.com/en/g/subway-surfers')

# Lean = sideways tilt of the torso (shoulder midpoint vs hip midpoint), as a fraction of torso length.
# 0.25 is roughly 15 degrees. You must come back under LEAN_RESET before another lean counts.
LEAN_TRIGGER = 0.25
LEAN_RESET = 0.12

# How far (fraction of the camera frame height) your shoulders must rise / drop from your calibrated standing
# height to count as a jump / crouch.
JUMP_THRESHOLD = 0.04
CROUCH_THRESHOLD = 0.12

# Consecutive frames with both hands above your head needed to press Space (start / restart).
FRAMES_TO_RESTART = 15

# T-pose (both arms straight out at shoulder height) held this many frames = Space in BOTH windows.
# TPOSE_SPAN: wrist-to-wrist distance must exceed this many shoulder widths (arms really stretched out).
FRAMES_FOR_SPACE_BOTH = 15
TPOSE_SPAN = 3.0

# 0 = fastest / least accurate pose model, 1 = default, 2 = slowest / most accurate.
MODEL_COMPLEXITY = 1

# Print every key press to the terminal (handy for debugging).
LOG_KEYS = True

mp_pose = mp.solutions.pose
mp_drawing = mp.solutions.drawing_utils
L = mp_pose.PoseLandmark


# ---------------------------------------------------------------------------------------------------------------------
# Browser side: one Chrome window per player, each owned by its own thread (Playwright's sync API is per-thread).
# ---------------------------------------------------------------------------------------------------------------------
class PlayerBrowser(threading.Thread):
    '''Opens a Chrome window for one player and performs actions sent to it via a queue (so the camera loop never
    waits on the browser).'''

    def __init__(self, name, profile_dir, x, y, width, height):
        super().__init__(daemon=True)
        self.name = name
        self.profile_dir = profile_dir
        self.geometry = (x, y, width, height)
        self.actions = queue.Queue()
        self.ready = threading.Event()
        self.error = None

    # --- called from the camera loop -----------------------------------------------------------------------------
    def press(self, key):
        self.actions.put(('press', key))

    def click_game(self):
        self.actions.put(('click_game', None))

    def stop(self):
        self.actions.put(('quit', None))

    # --- browser thread ------------------------------------------------------------------------------------------
    def run(self):
        from playwright.sync_api import sync_playwright
        x, y, width, height = self.geometry
        try:
            with sync_playwright() as p:
                launch_args = dict(
                    headless=False,
                    no_viewport=True,
                    ignore_default_args=['--enable-automation'],
                    args=[f'--window-position={x},{y}', f'--window-size={width},{height}',
                          # Keep both games running at full speed even though only one window has focus.
                          '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding',
                          '--disable-background-timer-throttling'],
                )
                try:
                    context = p.chromium.launch_persistent_context(self.profile_dir, channel='chrome', **launch_args)
                except Exception:
                    # No Google Chrome installed: fall back to Playwright's own Chromium
                    # (run `.venv/bin/playwright install chromium` once).
                    context = p.chromium.launch_persistent_context(self.profile_dir, **launch_args)
                page = context.pages[0] if context.pages else context.new_page()
                try:
                    page.goto(GAME_URL, wait_until='domcontentloaded', timeout=60000)
                except Exception as e:
                    print(f'[{self.name}] page load problem: {e}')
                self.ready.set()

                while True:
                    action, arg = self.actions.get()
                    if action == 'quit':
                        break
                    try:
                        if action == 'press':
                            page.keyboard.press(arg)
                        elif action == 'click_game':
                            self._click_game(page)
                    except Exception as e:
                        print(f'[{self.name}] {action} failed: {e}')
                context.close()
        except Exception as e:
            self.error = e
            print(f'[{self.name}] browser error: {e}')
            self.ready.set()

    @staticmethod
    def _click_game(page):
        '''Click the middle of the game (the biggest iframe on the page, else the middle of the window). This also
        gives the game keyboard focus inside its window.'''
        best = None
        for frame_el in page.query_selector_all('iframe'):
            box = frame_el.bounding_box()
            if box and box['width'] > 200 and box['height'] > 200:
                if best is None or box['width'] * box['height'] > best['width'] * best['height']:
                    best = box
        if best:
            page.mouse.click(best['x'] + best['width'] / 2, best['y'] + best['height'] / 2)
        else:
            size = page.evaluate('[window.innerWidth, window.innerHeight]')
            page.mouse.click(size[0] / 2, size[1] / 2)


# ---------------------------------------------------------------------------------------------------------------------
# Pose side: one Player per half of the camera picture.
# ---------------------------------------------------------------------------------------------------------------------
class Player:
    def __init__(self, name, browser, color):
        self.name = name
        self.browser = browser
        self.color = color
        self.pose = mp_pose.Pose(static_image_mode=False, model_complexity=MODEL_COMPLEXITY,
                                 min_detection_confidence=0.7, min_tracking_confidence=0.7)
        self.mid_y = None          # calibrated standing shoulder height (pixels); None until the first Space
        self.focused = False       # whether we've clicked into this player's game once (gives it keyboard focus)
        self.restart_counter = 0
        self.tpose_counter = 0
        self.wants_space_both = False   # set when this player holds a T-pose; the main loop presses Space for both
        self.current = None             # (landmarks, frame height) if this player is visible in the current frame
        self.pending_calibration = False
        self.lean_state = 'Center'  # 'Left' / 'Center' / 'Right'
        self.y_state = 'Standing'   # 'Jumping' / 'Standing' / 'Crouching'

    def _press(self, key, label):
        if LOG_KEYS:
            print(f'{self.name}: {label} -> {key}')
        self.browser.press(key)

    def _calibrate(self, lm, h):
        self.mid_y = int((lm[L.LEFT_SHOULDER].y + lm[L.RIGHT_SHOULDER].y) / 2 * h)
        self.lean_state = 'Center'
        self.y_state = 'Standing'

    def space(self, label):
        '''Press Space in this player's window and (re)calibrate their standing height.'''
        if self.current:
            self._calibrate(*self.current)
        else:
            self.pending_calibration = True  # not visible right now: calibrate as soon as they are
        if not self.focused:
            # Very first time only: click into the game so its window has keyboard focus.
            self.browser.click_game()
            self.focused = True
        self._press('Space', label)

    def update(self, image):
        '''Run pose detection on this player's image, act on gestures and draw the status. Returns the drawn image.'''
        h, w, _ = image.shape
        results = self.pose.process(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        out = image.copy()

        def text(msg, row, color=None, scale=1.6):
            cv2.putText(out, msg, (8, 30 + 34 * row), cv2.FONT_HERSHEY_PLAIN, scale, color or self.color, 2)

        text(self.name, 0, scale=2.2)

        if not results.pose_landmarks:
            self.restart_counter = self.tpose_counter = 0
            self.current = None
            text('NOT SEEN - step into your half', 1, (0, 0, 255))
            return out

        mp_drawing.draw_landmarks(out, results.pose_landmarks, mp_pose.POSE_CONNECTIONS,
                                  mp_drawing.DrawingSpec(color=(255, 255, 255), thickness=2, circle_radius=2),
                                  mp_drawing.DrawingSpec(color=self.color, thickness=2, circle_radius=2))
        lm = results.pose_landmarks.landmark
        self.current = (lm, h)
        if self.pending_calibration:
            self._calibrate(lm, h)
            self.pending_calibration = False

        def px(point):
            return lm[point].x * w, lm[point].y * h

        ls, rs = px(L.LEFT_SHOULDER), px(L.RIGHT_SHOULDER)
        lh, rh = px(L.LEFT_HIP), px(L.RIGHT_HIP)
        lw, rw = px(L.LEFT_WRIST), px(L.RIGHT_WRIST)
        shoulder_mid = ((ls[0] + rs[0]) / 2, (ls[1] + rs[1]) / 2)
        hip_mid = ((lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2)
        shoulder_width = max(hypot(ls[0] - rs[0], ls[1] - rs[1]), 1)

        hands_up = lw[1] < px(L.NOSE)[1] and rw[1] < px(L.NOSE)[1]
        tpose = (abs(lw[1] - shoulder_mid[1]) < 0.6 * shoulder_width and
                 abs(rw[1] - shoulder_mid[1]) < 0.6 * shoulder_width and
                 hypot(lw[0] - rw[0], lw[1] - rw[1]) > TPOSE_SPAN * shoulder_width)

        # ---- T-pose: Space in BOTH windows (handled by the main loop) ---------------------------------------------
        if tpose:
            self.tpose_counter += 1
            text(f'SPACE BOTH {self.tpose_counter}/{FRAMES_FOR_SPACE_BOTH}', 1, (255, 0, 255))
            if self.tpose_counter == FRAMES_FOR_SPACE_BOTH:
                self.wants_space_both = True
            return out  # don't treat outstretched arms as leaning / jumping
        self.tpose_counter = 0

        # ---- Both hands above head: Space in this player's window (start / restart) -------------------------------
        if hands_up:
            self.restart_counter += 1
            text(f'Space {self.restart_counter}/{FRAMES_TO_RESTART}', 1, (0, 255, 255))
            if self.restart_counter == FRAMES_TO_RESTART:
                self.space('hands up')
            return out  # don't treat raised arms as leaning / jumping
        self.restart_counter = 0

        # Nothing else happens until a Space has set your standing height.
        if self.mid_y is None:
            text('HANDS UP or T-POSE TO START', 1)
            return out

        # ---- Lean left / right (one press per lean, must straighten up in between) ---------------------------------
        hips_visible = min(lm[L.LEFT_HIP].visibility, lm[L.RIGHT_HIP].visibility) > 0.5
        if hips_visible:
            torso = max(hypot(shoulder_mid[0] - hip_mid[0], shoulder_mid[1] - hip_mid[1]), 1)
            # The picture is mirrored, so leaning to your left moves your shoulders to the left of your hips.
            lean = (shoulder_mid[0] - hip_mid[0]) / torso
            if self.lean_state == 'Center':
                if lean < -LEAN_TRIGGER:
                    self.lean_state = 'Left'
                    self._press('ArrowLeft', 'lean left')
                elif lean > LEAN_TRIGGER:
                    self.lean_state = 'Right'
                    self._press('ArrowRight', 'lean right')
            elif abs(lean) < LEAN_RESET:
                self.lean_state = 'Center'
            cv2.line(out, tuple(map(int, hip_mid)), tuple(map(int, shoulder_mid)), (0, 255, 255), 3)
            text(f'Lean: {self.lean_state} ({lean:+.2f})', 1)
        else:
            text('Hips not visible - step back', 1, (0, 0, 255))

        # ---- Jump / crouch ------------------------------------------------------------------------------------------
        actual_mid_y = shoulder_mid[1]
        if actual_mid_y < self.mid_y - JUMP_THRESHOLD * h:
            posture = 'Jumping'
        elif actual_mid_y > self.mid_y + CROUCH_THRESHOLD * h:
            posture = 'Crouching'
        else:
            posture = 'Standing'
        if posture != self.y_state:
            if self.y_state == 'Standing' and posture == 'Jumping':
                self._press('ArrowUp', 'jump')
            elif self.y_state == 'Standing' and posture == 'Crouching':
                self._press('ArrowDown', 'crouch')
            self.y_state = posture if self.y_state == 'Standing' or posture == 'Standing' else self.y_state
        cv2.line(out, (0, self.mid_y), (w, self.mid_y), (255, 255, 255), 1)
        text(posture, 2)
        return out


# ---------------------------------------------------------------------------------------------------------------------
# Camera helpers (same approach as the 1-player script: skip cameras that only give a black picture).
# ---------------------------------------------------------------------------------------------------------------------
def open_camera(index):
    cap = cv2.VideoCapture(index, cv2.CAP_AVFOUNDATION) if sys.platform == 'darwin' else cv2.VideoCapture(index)
    cap.set(3, 1280)
    cap.set(4, 720)
    return cap


def camera_shows_picture(cap, tries=40):
    for _ in range(tries):
        ok, frame = cap.read()
        if ok and frame is not None and frame.mean() > 10:
            return True
    return False


def find_camera(skip=()):
    for index in range(4):
        if index in skip:
            continue
        cap = open_camera(index)
        if cap.isOpened() and camera_shows_picture(cap):
            print(f'Using camera #{index}')
            return cap
        cap.release()
    return None


def screen_size():
    try:
        import pyautogui
        return tuple(pyautogui.size())
    except Exception:
        return 1470, 956


def main():
    # ---- Cameras ------------------------------------------------------------------------------------------------
    if os.environ.get('CAMERA_INDEX'):
        cam1 = open_camera(int(os.environ['CAMERA_INDEX']))
    else:
        cam1 = find_camera()
    cam2 = open_camera(int(os.environ['P2_CAMERA_INDEX'])) if os.environ.get('P2_CAMERA_INDEX') else None
    if cam1 is None or not cam1.isOpened() or (cam2 is not None and not cam2.isOpened()):
        print('\n[!] Could not open the webcam. Allow camera access for Terminal in')
        print('    System Settings > Privacy & Security > Camera, then quit and reopen Terminal.')
        sys.exit(1)

    # ---- Browser windows: left and right half of the screen -----------------------------------------------------
    screen_w, screen_h = screen_size()
    half = screen_w // 2
    here = os.path.dirname(os.path.abspath(__file__))
    browsers = [PlayerBrowser('P1', os.path.join(here, '.profiles', 'p1'), 0, 0, half, screen_h),
                PlayerBrowser('P2', os.path.join(here, '.profiles', 'p2'), half, 0, half, screen_h)]
    for b in browsers:
        b.start()
    print('Opening the two game windows...')
    for b in browsers:
        b.ready.wait(90)
    if any(b.error for b in browsers):
        print('[!] Could not open the browser windows (see the error above).')
        sys.exit(1)

    players = [Player('P1', browsers[0], (255, 160, 0)), Player('P2', browsers[1], (0, 140, 255))]

    # ---- Preview window: small, bottom-centre, on top --------------------------------------------------------------
    window = 'Two Player Pose Control'
    cv2.namedWindow(window, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window, 640, 360)
    cv2.moveWindow(window, half - 320, screen_h - 400)
    try:
        cv2.setWindowProperty(window, cv2.WND_PROP_TOPMOST, 1)
    except Exception:
        pass

    print('Ready. P1 stands on the LEFT, P2 on the RIGHT. Hands up = Space for you, T-pose = Space for both. Esc/q in the preview to quit.')
    last = time()
    try:
        while True:
            ok, frame = cam1.read()
            if not ok:
                continue
            frame = cv2.flip(frame, 1)  # mirror view: stand on the left to be on the left

            if cam2 is None:
                # One camera: P1 = left half, P2 = right half.
                mid = frame.shape[1] // 2
                views = [frame[:, :mid], frame[:, mid:]]
            else:
                ok2, frame2 = cam2.read()
                if not ok2:
                    continue
                frame2 = cv2.flip(frame2, 1)
                frame2 = cv2.resize(frame2, (int(frame2.shape[1] * frame.shape[0] / frame2.shape[0]), frame.shape[0]))
                views = [frame, frame2]

            drawn = [player.update(view) for player, view in zip(players, views)]

            # Either player's T-pose presses Space for both players.
            if any(p.wants_space_both for p in players):
                who = ' + '.join(p.name for p in players if p.wants_space_both)
                for p in players:
                    p.wants_space_both = False
                    p.space(f'T-pose by {who} (both)')
            preview = cv2.hconcat(drawn)
            divider_x = drawn[0].shape[1]
            cv2.line(preview, (divider_x, 0), (divider_x, preview.shape[0]), (255, 255, 255), 3)

            now = time()
            fps = 1.0 / max(now - last, 1e-6)
            last = now
            cv2.putText(preview, f'FPS: {int(fps)}', (divider_x - 60, preview.shape[0] - 12),
                        cv2.FONT_HERSHEY_PLAIN, 1.4, (0, 255, 0), 2)

            cv2.imshow(window, preview)
            k = cv2.waitKey(1) & 0xFF
            if k in (27, ord('q')):
                break
    finally:
        for b in browsers:
            b.stop()
        for b in browsers:
            b.join(5)
        cam1.release()
        if cam2 is not None:
            cam2.release()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
