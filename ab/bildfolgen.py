import json, cv2, numpy as np
from pathlib import Path
b = Path(__file__).parent
clips = json.load(open(b/"clips.json", encoding="utf-8"))
(b/"bildfolgen").mkdir(exist_ok=True)
for c in clips:
    cap = cv2.VideoCapture(str(b/"clips"/(c["id"]+".mp4")))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fr = []
    for i in range(6):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int((i+0.5)*n/6))
        ok, f = cap.read()
        if not ok: f = fr[-1] if fr else np.zeros((112,200,3),np.uint8)
        h, w = f.shape[:2]
        fr.append(cv2.resize(f, (200, max(1,int(h*200/w)))))
    H = max(f.shape[0] for f in fr)
    fr = [cv2.copyMakeBorder(f,0,H-f.shape[0],0,0,cv2.BORDER_CONSTANT) for f in fr]
    cv2.imwrite(str(b/"bildfolgen"/(c["id"]+".jpg")), np.hstack(fr))
print(len(clips))
