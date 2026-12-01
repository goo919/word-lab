# Word Lab

유튜브 링크를 넣으면 자막을 가져와서 Claude가 단어장을 만들어 주는 개인용 사이트예요.
폰에서 쓰고, 컴퓨터는 꺼져 있어도 돼요.

- **화면**: GitHub Pages (`index.html`)
- **자막 가져오기 + 단어 정리**: GitHub Actions (`scripts/process.py`)
- **저장**: 저장소의 `data/` 폴더

## 어떻게 돌아가나

1. 폰에서 사이트를 열고 유튜브 링크를 넣어요.
2. 사이트가 저장소의 `requests/` 폴더에 요청 파일을 올려요.
3. GitHub Actions가 자동으로 돌면서 자막을 가져오고 Claude API로 단어장을 만들어요.
4. 결과가 `data/영상ID.json`에 저장되면 사이트에 단어장이 떠요. 보통 1~3분 걸려요.

---

## 처음 설정 (한 번만)

### 1. 저장소 만들기

1. GitHub에서 **New repository**를 눌러요.
2. 이름은 `word-lab`처럼 정하고 **Public**으로 만들어요.
   (무료 계정은 Public이어야 GitHub Pages를 쓸 수 있어요. API 키는 숨겨지지만 단어장 내용은 남이 볼 수 있어요.)
3. **uploading an existing file**을 눌러서 이 폴더 안의 파일을 전부 끌어다 놓고 **Commit changes**를 눌러요.

> **주의:** 맥 Finder에서는 `.github` 폴더가 숨겨져 있어요. Finder에서 `Cmd + Shift + .`을 누르면 보여요.
> `.github` 폴더가 빠지면 자동 처리가 안 돼요. 올린 뒤 저장소에 `.github/workflows/process.yml`이 있는지 꼭 확인하세요.

### 2. Claude API 키 넣기

1. 저장소 **Settings → Secrets and variables → Actions**로 가요.
2. **New repository secret**을 눌러요.
3. Name: `ANTHROPIC_API_KEY`, Secret: 자기 API 키를 넣고 저장해요.

API 키는 여기에만 넣어요. 코드나 채팅, 다른 곳에 붙여 넣지 마세요.

### 3. Actions 쓰기 권한 켜기

**Settings → Actions → General** 맨 아래 **Workflow permissions**에서
**Read and write permissions**를 고르고 저장해요.

### 4. GitHub Pages 켜기

**Settings → Pages**에서 Source를 **Deploy from a branch**, Branch를 **main / (root)**로 하고 저장해요.
1~2분 뒤 `https://내아이디.github.io/word-lab/` 주소가 생겨요.

### 5. 폰에서 쓸 토큰 만들기

사이트가 요청 파일을 올리려면 토큰이 필요해요.

1. GitHub 오른쪽 위 프로필 → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**
2. Expiration: 원하는 기간 (1년 정도)
3. Repository access: **Only select repositories** → `word-lab`만 선택
4. Permissions → Repository permissions → **Contents: Read and write**
5. **Generate token**을 누르고 나온 `github_pat_...`를 복사해요. (이 화면을 벗어나면 다시 못 봐요.)

이 토큰은 `word-lab` 저장소 하나만 건드릴 수 있어요.

### 6. 폰에서 열기

1. 폰 사파리로 `https://내아이디.github.io/word-lab/`을 열어요.
2. **설정**에 아이디, 저장소 이름, 토큰을 넣고 **저장** → **연결 확인**을 눌러요.
3. 공유 버튼 → **홈 화면에 추가**를 하면 앱처럼 쓸 수 있어요.

토큰은 그 폰 브라우저에만 저장돼요. 저장소에는 안 올라가요.

---

## 쓰는 법

- 유튜브 링크를 넣고 **단어장 만들기**를 눌러요.
- **▶ 0:25** 버튼: 영상이 그 장면으로 넘어가요. 작가 목소리로 진짜 발음을 들을 수 있어요.
- **🔊** 버튼: 단어나 문장을 기계 음성으로 읽어 줘요. 끊어 읽기에서는 천천히 읽어요.
- 단어는 몸·감각 / 작업·재료 / 개념·이론 / 기타로 나눠서 볼 수 있어요.

### 자막을 못 가져올 때

유튜브가 GitHub 서버의 자막 요청을 막을 때가 있어요. 그러면 사이트에 안내가 떠요.

1. 유튜브 앱이나 사이트에서 영상 설명란 맨 아래 **스크립트 표시**를 눌러요.
2. 스크립트를 전체 복사해요.
3. 사이트의 **자막을 못 가져오면 여기에 스크립트 붙여 넣기**를 열고 붙여 넣은 뒤 다시 눌러요.

`0:25`, `25초`, `챕터 2: …` 같은 줄은 알아서 정리돼요.

---

## 비용

- GitHub Pages, GitHub Actions: Public 저장소는 무료
- Claude API: 쓴 만큼. 5분짜리 영상 하나에 보통 몇십 원, 한 시간짜리 강연이면 몇백 원 정도

모델을 바꾸고 싶으면 **Settings → Secrets and variables → Actions → Variables**에
`CLAUDE_MODEL`을 만들고 모델 이름을 넣어요. 안 넣으면 `claude-sonnet-5-5`를 써요.

## 문제가 생기면

- 저장소 **Actions** 탭에서 실행 기록을 눌러 보면 어디서 멈췄는지 나와요.
- `ANTHROPIC_API_KEY` 관련 오류: 2번 단계의 이름이 정확한지 확인해요.
- `403` 또는 push 오류: 3번 단계의 쓰기 권한을 확인해요.
- 사이트에서 연결 실패: 설정의 아이디·저장소 이름·토큰과 토큰 권한(Contents 읽기/쓰기)을 확인해요.

## 파일 구성

```
index.html                    폰용 화면
scripts/process.py            자막 가져오기 + Claude로 단어 정리
.github/workflows/process.yml 요청이 오면 process.py를 실행
data/                         만들어진 단어장 (index.json = 목록)
requests/                     처리 대기 중인 요청 (처리 후 자동 삭제)
```
