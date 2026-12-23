#!/usr/bin/env python3
"""MovieMimicking 음원을 edge-tts 로 만든다.

data/scenes.json 이 원본이다. 대사가 바뀌면 다시 돌리면 바뀐 것만 새로 만든다.
등장인물마다 다른 목소리( characters[spk].voice / rate / pitch )를 쓴다.

  문장        assets/audio/<장면>/<part>-NN.mp3     (등장인물 목소리)
  핵심 표현   assets/audio/<장면>/exp-eNN.mp3        (narrator 목소리)

사용:
  python3 tools/gen_audio.py            # 없는 파일 + 문장이 바뀐 파일만
  python3 tools/gen_audio.py --force    # 전부 다시
"""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess

import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENES = os.path.join(ROOT, "data", "scenes.json")
MANIFEST = os.path.join(ROOT, "tools", "audio_manifest.json")


def load_manifest():
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_manifest(m):
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1, sort_keys=True)


def key_hash(voice, rate, pitch, text):
    raw = "|".join([voice, rate or "+0%", pitch or "+0Hz", text])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def probe_duration(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path], text=True).strip()
    return round(float(out), 2)


async def synth(job, sem, retries=4):
    key, text, path, voice, rate, pitch = job
    os.makedirs(os.path.dirname(path), exist_ok=True)
    async with sem:
        for attempt in range(1, retries + 1):
            try:
                comm = edge_tts.Communicate(text, voice, rate=rate or "+0%", pitch=pitch or "+0Hz")
                tmp = path + ".part"
                await comm.save(tmp)
                if os.path.getsize(tmp) < 1200:
                    raise RuntimeError("too small %d" % os.path.getsize(tmp))
                os.replace(tmp, path)
                return key, True
            except Exception as e:  # noqa: BLE001
                print(f"  retry {attempt}/{retries} {os.path.basename(path)}: {e}", flush=True)
                await asyncio.sleep(1.2 * attempt)
        return key, False


async def main_async(args):
    with open(SCENES, encoding="utf-8") as f:
        data = json.load(f)
    manifest = load_manifest()
    jobs = []
    all_keys = set()

    def add(key, text, relpath, voice, rate, pitch):
        path = os.path.join(ROOT, relpath)
        h = key_hash(voice, rate, pitch, text)
        all_keys.add(key)
        if not args.force and os.path.exists(path) and manifest.get(key) == h:
            return
        jobs.append((key, text, path, voice, rate, pitch, h))

    for scene in data["scenes"]:
        sid = scene["id"]
        chars = scene["characters"]
        narr = scene.get("narrator") or {"voice": "en-US-JennyNeural", "rate": "+0%", "pitch": "+0Hz"}
        for part in scene["parts"]:
            for ln in part["lines"]:
                ch = chars[ln["speaker"]]
                add(f"{sid}|{ln['id']}", ln.get("say") or ln["en"], ln["audio"],
                    ch["voice"], ch.get("rate"), ch.get("pitch"))
        for ex in scene.get("expressions", []):
            add(f"{sid}|exp|{ex['id']}", ex.get("say") or ex["phrase"], ex["audio"],
                narr["voice"], narr.get("rate"), narr.get("pitch"))

    manifest = {k: h for k, h in manifest.items() if k in all_keys}

    if jobs:
        print(f"생성할 음원 {len(jobs)}개 (동시 6)")
        sem = asyncio.Semaphore(6)
        results = await asyncio.gather(*[synth(j[:6], sem) for j in jobs])
        ok = 0
        for (key, _t, _p, _v, _r, _pi, h), (k, good) in zip(jobs, results):
            if good:
                manifest[k] = h
                ok += 1
        print(f"완료 {ok}/{len(jobs)}")
        if ok != len(jobs):
            save_manifest(manifest)
            return 1
    else:
        print("모든 음원이 최신입니다.")

    # ffprobe 로 길이를 재서 scenes.json 의 duration 에 넣는다 (쉼 시간 계산에 사용)
    changed = 0
    for scene in data["scenes"]:
        for part in scene["parts"]:
            for ln in part["lines"]:
                p = os.path.join(ROOT, ln["audio"])
                if not os.path.exists(p):
                    print("  MISSING", ln["audio"])
                    return 1
                d = probe_duration(p)
                if abs((ln.get("duration") or 0) - d) > 0.001:
                    ln["duration"] = d
                    changed += 1
        for ex in scene.get("expressions", []):
            p = os.path.join(ROOT, ex["audio"])
            if not os.path.exists(p):
                print("  MISSING", ex["audio"])
                return 1
            d = probe_duration(p)
            if abs((ex.get("duration") or 0) - d) > 0.001:
                ex["duration"] = d
                changed += 1
    save_manifest(manifest)
    if changed:
        with open(SCENES, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"길이 갱신 {changed}개")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    raise SystemExit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
