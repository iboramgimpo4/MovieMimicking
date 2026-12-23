# 🎬 Movie Mimicking

영화 한 장면을 **0.70× → 0.85× → 1.00×** 세 번 듣고 사이사이에 따라 말하는 학생용 영화 쉐도잉(미미킹) 정적 웹앱입니다.

- 배포 주소: <https://iboramgimpo4.github.io/MovieMimicking/>
- 로그인·DB·Supabase 없음 — GitHub Pages 정적 CDN이라 수백~수천 명이 동시에 접속해도 서버 부담이 없습니다.
- 문장마다 mp3 **1개**만 두고 HTML5 `<audio>`의 `playbackRate`(0.7 / 0.85 / 1.0, `preservesPitch = true`)로 속도를 바꿉니다.

## 지금 수록된 장면

| 작품 | 장면 | 클립 | 구성 |
| --- | --- | --- | --- |
| Inside Out (인사이드 아웃, 2015) | 저녁 식탁 장면 | 자막 없는 2분 11초 클립 `s3Co3y--8gY` | 3파트 · 42문장 · 핵심 표현 12개 · mp3 54개 |

대본은 2분 11초 클립에 맞춰 트리밍했습니다.
- 시작: `Mom: So! How was the first day of school?` (Part 1)
- 끝: `Mom's Sadness: Well, that was a disaster.` (Part 3)

## 학습 기능

- **3단계 자동 따라 말하기**: 문장을 누르면 `0.70×` 재생 → 따라 말하기 쉼(문장 길이에 비례, 1.2~3.2초) → `0.85×` → 쉼 → `1.00×`. 단계 표시(1/3·0.70×)·진행 바·백분율이 실시간으로 갱신됩니다.
- **연습 모드**: `3단계 자동` / `0.70×만` / `0.85×만` / `1.00×만`
- **전체 연속 연습 / 이 파트 연속 연습** + `일시정지·계속하기` + `멈추기`
- **따라 말하기 쉼 시간** ON/OFF
- **해석 보기 / 가리기** (전체 + 문장별 👁 버튼)
- **핵심 표현 12개**: 표현 듣기(1.0×) · 🐢 0.7× 천천히 · 📖 예문 듣기(해당 문장으로 이동해 재생)
- 상단 **작품·장면 선택기** — `data/scenes.json`에 장면을 추가하면 목록에 자동으로 나타납니다.

## 폴더 구조

```
index.html                     페이지 뼈대
css/style.css                  영화관 느낌의 다크 테마(반응형)
js/app.js                      대본 렌더링 + 오디오 3단계 재생 엔진
data/scenes.json               모든 작품·장면·대사·해석·표현·목소리 설정 (원본)
assets/audio/inside-out-dinner/  문장 42개(p1-01.mp3…) + 핵심 표현 12개(exp-e01.mp3…)
assets/favicon.svg
tools/gen_audio.py             edge-tts 음원 생성 (+ ffprobe 길이 → scenes.json)
tools/verify_audio.py          ffprobe·volumedetect 검사(깨진 파일·무음 0건)
tools/test_page.py             Playwright 검증(로컬·라이브 공용)
tools/audio_manifest.json      음원 해시 기록(바뀐 문장만 다시 생성)
```

## 새 작품·장면 추가하기

1. `data/scenes.json`의 `scenes` 배열에 장면 객체를 하나 더 넣습니다.
   - `characters`: 등장인물별 `name`·`ko`·`emoji`·`color` 와 edge-tts 목소리(`voice`, `rate`, `pitch`)
   - `parts`: 파트별 `lines` (`id`, `speaker`, `hint`, `en`, `ko`, `say`(읽을 때 다르게 읽어야 할 문장), `audio`)
   - `expressions`: `phrase`, `ko`, `note`, `lineId`, `say`, `audio`
   - `youtube`: `id`, `embed`, `url`, `title`, `duration`
2. `python3 tools/gen_audio.py` → 새로 추가·수정된 문장만 mp3 로 만들고 길이를 채웁니다.
3. `python3 tools/verify_audio.py` → 모든 mp3 검사.
4. `python3 tools/test_page.py <URL> <prefix>` → Playwright 로 확인.

## 등장인물 목소리 (edge-tts)

| 인물 | 목소리 | 인물 | 목소리 |
| --- | --- | --- | --- |
| Mom | en-US-JennyNeural | Dad | en-US-AndrewNeural |
| Riley | en-US-AnaNeural (어린이) | Disgust (까칠이) | en-US-AriaNeural |
| Anger (버럭) | en-US-GuyNeural | Fear (소심이) | en-US-EricNeural |
| Mom's Sadness | en-US-AvaNeural | Mom's Disgust | en-US-MichelleNeural |
| Mom's Anger | en-US-EmmaNeural | Mom's Emotions | en-US-AvaMultilingualNeural |
| Dad's Anger | en-US-ChristopherNeural | Dad's Fear | en-US-BrianNeural |
| 핵심 표현 나레이터 | en-US-JennyNeural | | |
