import os
import math
import datetime
import numpy as np
import cv2

WIDTH, HEIGHT = 1080, 1920
FPS = 60
DURATION = 30.0  # GitHub Actions runners ke liye fast & clean runtime
TOTAL_FRAMES = int(FPS * DURATION)

TOPICS = [
    ("WHO BECOMES THE BEST?", "TALENT", "HARD WORK", "CONSISTENCY", "SCORE", 365),
    ("WHO FINISHES THE RUN?", "COMFORT", "DISCIPLINE", "OBSESSION", "KM", 42),
    ("WHO LIFTS IT?", "LAZY", "HARD WORK", "REVENGE", "KG", 200),
    ("WHO CROSSES THE GAP?", "OVERTHINK", "ACTION", "FEARLESS", "PLATFORMS", 20),
    ("WHO BUILDS THE TOWER?", "ARROGANCE", "DISCIPLINE", "HUMILITY", "METRES", 50),
    ("WHO SAVES THE FORTUNE?", "SPENDER", "INVESTOR", "COMPOUNDER", "LAKHS", 100),
    ("WHO MASTERS THE SKILL?", "GIFTED", "RELENTLESS", "OBSESSED", "HOURS", 1000),
    ("WHO SURVIVES THE STORM?", "WEAK", "TOUGH", "UNBREAKABLE", "DAYS", 100),
]

def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)

def draw_stickman(img, x, y, phase, bgr, glow_bgr=None, glow_str=0.0, quit_mode=False):
    if glow_bgr and glow_str > 0.02:
        ov = img.copy()
        cv2.circle(ov, (int(x), int(y - 55)), int(95 * glow_str + 20), glow_bgr, -1, cv2.LINE_AA)
        cv2.addWeighted(ov, 0.16 * glow_str, img, 1.0 - 0.16 * glow_str, 0, img)

    if quit_mode:
        cv2.circle(img, (int(x + 25), int(y + 18)), 18, bgr, -1, cv2.LINE_AA)
        cv2.line(img, (int(x - 25), int(y + 25)), (int(x + 20), int(y + 22)), bgr, 9, cv2.LINE_AA)
        return

    bob = -7.0 * abs(math.sin(phase))
    hy = y + bob
    sh_x, sh_y = x + 16, hy - 68
    hd_x, hd_y = sh_x + 10, sh_y - 28

    cv2.circle(img, (int(hd_x), int(hd_y)), 20, bgr, -1, cv2.LINE_AA)
    cv2.line(img, (int(x), int(hy)), (int(sh_x), int(sh_y)), bgr, 11, cv2.LINE_AA)

    swing = 26.0 * math.sin(phase)
    cv2.line(img, (int(x), int(hy)), (int(x + swing), int(hy + 72)), bgr, 9, cv2.LINE_AA)
    cv2.line(img, (int(x), int(hy)), (int(x - swing), int(hy + 72)), bgr, 9, cv2.LINE_AA)
    cv2.line(img, (int(sh_x), int(sh_y)), (int(sh_x - swing * 0.8), int(sh_y + 42)), bgr, 8, cv2.LINE_AA)
    cv2.line(img, (int(sh_x), int(sh_y)), (int(sh_x + swing * 0.8), int(sh_y + 42)), bgr, 8, cv2.LINE_AA)

def main():
    doy = datetime.datetime.now(datetime.timezone.utc).timetuple().tm_yday
    title, c1, c2, c3, unit, target = TOPICS[doy % len(TOPICS)]
    date_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d")
    out_file = f"vs_{date_str}_{c3.lower().replace(' ', '_')}_60fps.mp4"

    vw = None
    for codec in ["mp4v", "avc1", "H264"]:
        cand = cv2.VideoWriter(out_file, cv2.VideoWriter_fourcc(*codec), FPS, (WIDTH, HEIGHT), True)
        if cand.isOpened():
            vw = cand
            break
    assert vw is not None, "Failed to open OpenCV VideoWriter"

    bg = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    bg[:, :, 0], bg[:, :, 1], bg[:, :, 2] = 8, 5, 5

    white = (250, 246, 245)
    grey = (100, 92, 90)
    gold = (64, 210, 255)
    crimson = (56, 36, 242)
    lanes = [210, 540, 870]

    for f in range(TOTAL_FRAMES):
        t = f / FPS
        u = min(1.0, t / (DURATION - 3.0))

        p1 = min(target * 0.35, target * 0.35 * (u / 0.45)) if t < 13.5 else target * 0.35
        p2 = target * 0.82 * u
        p3 = target * (0.4 * u + 0.6 * (u ** 1.3))

        frame = bg.copy()
        cv2.putText(frame, title, (80, 125), cv2.FONT_HERSHEY_DUPLEX, 1.35, white, 3, cv2.LINE_AA)

        vals = [p1, p2, p3]
        names = [c1, c2, c3]
        for idx, (cx, name, val) in enumerate(zip(lanes, names, vals)):
            quitted = (idx == 0 and t >= 13.5)
            lbl_col = grey if quitted else (crimson if idx == 2 else white)
            cv2.putText(frame, name, (cx - 95, 225), cv2.FONT_HERSHEY_DUPLEX, 0.78, lbl_col, 2, cv2.LINE_AA)
            cv2.putText(frame, f"{int(val)}/{target} {unit}", (cx - 85, 280), cv2.FONT_HERSHEY_DUPLEX, 0.85, gold if val >= target else white, 2, cv2.LINE_AA)

            track_y = 1450 - (val / max(1, target)) * 850
            cv2.rectangle(frame, (cx - 75, int(track_y + 72)), (cx + 75, int(track_y + 86)), (55, 45, 43), -1)

            glow = crimson if idx == 2 else None
            gstr = smoothstep(8.0, 24.0, t) if idx == 2 else 0.0
            draw_stickman(frame, cx - 12, track_y, t * (11.0 if idx == 2 else 8.0), lbl_col, glow, gstr, quitted)

            if quitted and t <= 19.5:
                cv2.putText(frame, "QUIT.", (cx - 42, int(track_y - 95)), cv2.FONT_HERSHEY_DUPLEX, 0.9, crimson, 2, cv2.LINE_AA)

        vw.write(frame)

    vw.release()
    print(f"Rendered: {out_file}")
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a") as gh:
            gh.write(f"mp4_path={out_file}\n")

if __name__ == "__main__":
    main()
