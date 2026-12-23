#!/usr/bin/env python3
"""생성된 mp3 전체를 ffprobe 와 volumedetect 로 검사한다 (깨진 파일·무음 0건).

  python3 tools/verify_audio.py
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENES = os.path.join(ROOT, "data", "scenes.json")


def check_file(path):
    """(ok, info, reason) — ffprobe 길이, 볼륨(무음 여부) 검사"""
    if not os.path.exists(path):
        return False, None, "missing"
    size = os.path.getsize(path)
    if size < 1200:
        return False, None, f"too small ({size}B)"
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries",
             "format=duration,bit_rate:stream=codec_name,sample_rate,channels",
             "-of", "json", path], text=True)
        info = json.loads(out)
        dur = float(info["format"]["duration"])
        st = info["streams"][0]
        if dur < 0.25:
            return False, None, f"too short ({dur:.2f}s)"
        # volumedetect: mean_volume, max_volume
        err = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True).stderr
        mean = re.search(r"mean_volume:\s*(-?[\d.]+) dB", err)
        peak = re.search(r"max_volume:\s*(-?[\d.]+) dB", err)
        if not mean or not peak:
            return False, None, "volumedetect failed"
        mean_db, peak_db = float(mean.group(1)), float(peak.group(1))
        if peak_db < -40.0:
            return False, None, f"silent (peak {peak_db} dB)"
        return True, {"duration": round(dur, 2), "size": size, "mean_db": mean_db,
                      "peak_db": peak_db, "codec": st.get("codec_name"),
                      "sample_rate": st.get("sample_rate"), "channels": st.get("channels")}, ""
    except Exception as e:  # noqa: BLE001
        return False, None, f"ffprobe error: {e}"


def main():
    with open(SCENES, encoding="utf-8") as f:
        data = json.load(f)
    items = []
    for scene in data["scenes"]:
        for part in scene["parts"]:
            for ln in part["lines"]:
                items.append(("line", f"{scene['id']}/{ln['id']}", os.path.join(ROOT, ln["audio"]), ln.get("duration")))
        for ex in scene.get("expressions", []):
            items.append(("expr", f"{scene['id']}/{ex['id']}", os.path.join(ROOT, ex["audio"]), ex.get("duration")))

    bad = []
    total = 0
    for kind, name, path, declared in items:
        ok, info, why = check_file(path)
        if not ok:
            bad.append((kind, name, why))
            print(f"  FAIL {kind:4} {name}: {why}")
            continue
        total += info["size"]
        if declared is not None and abs(declared - info["duration"]) > 0.02:
            bad.append((kind, name, f"duration mismatch scenes.json={declared} file={info['duration']}"))
            print(f"  FAIL {kind:4} {name}: duration mismatch {declared} vs {info['duration']}")
            continue
        print(f"  ok   {kind:4} {name:18} {info['duration']:5.2f}s  {info['size']//1024:3d}KB  "
              f"mean {info['mean_db']:6.1f} dB  peak {info['peak_db']:6.1f} dB")
    print(f"\n검사 {len(items)}개 · 통과 {len(items) - len(bad)} · 실패 {len(bad)} · 총 용량 {total/1024/1024:.2f} MB")
    # 디스크에 남은 고아 mp3(어느 항목도 참조하지 않는 파일) 확인
    referenced = {os.path.abspath(p) for _, _, p, _ in items}
    orphan = []
    audio_root = os.path.join(ROOT, "assets", "audio")
    for dp, _dn, fn in os.walk(audio_root):
        for n in fn:
            fp = os.path.abspath(os.path.join(dp, n))
            if n.lower().endswith(".mp3") and fp not in referenced:
                orphan.append(os.path.relpath(fp, ROOT))
    if orphan:
        print("참조되지 않는 mp3:", orphan)
        bad.append(("orphan", "", str(orphan)))
    else:
        print("참조되지 않는 mp3: 0개")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
