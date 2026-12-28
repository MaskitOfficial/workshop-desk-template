# `workshop-desk-template` v1.2.0

특정 AI 도구나 모델이 바뀌어도 내 PC 폴더 안에 업무 규칙 · 재사용 매뉴얼 · 지식함이 자산으로 남는 개인 Agentic Workspace 스타터 템플릿입니다. Windows 10/11과 macOS에서 `Claude Code` · `Antigravity` · `Codex` 3대 에이전트를 모두 지원하며, 템플릿 원본은 그대로 둔 채 상위 폴더에 나만의 독립 작업장(`../<name>-desk`)을 5분 만에 만들어 줍니다.

> 공개 실무 교본 『AI에게 일 맡기는 법』 (5부 16챕터 오픈 실무 웹 핸드북): **https://ax.maskit.co.kr/handbook/**

## 목차

1. [이 작업장으로 무엇을 할 수 있나요?](#1-이-작업장으로-무엇을-할-수-있나요) — 5가지 실무와 6개 직무 지도
2. [**5분 시작하기**](#2-5분-시작하기) — 처음 시작하시는 분 (비개발자 복붙 1번)
3. [**기존 작업장 업데이트**](#3-기존-작업장-업데이트) — 이미 작업장을 쓰고 계신 분 (복붙 1번)
4. [첫날 바로 따라 해보는 실전 요청 5선](#4-첫날-바로-따라-해보는-실전-요청-5선)
5. [내 작업장 이해하기와 확장 로드맵](#5-내-작업장-이해하기와-확장-로드맵) — 폴더, 지식함, 보안, 다른 PC 동기화
6. [자주 묻는 질문 (FAQ)](#6-자주-묻는-질문-faq)
7. [기술 참고 및 라이선스](#7-기술-참고-및-라이선스)

---

## 1. 이 작업장으로 무엇을 할 수 있나요?

일회성 웹 채팅창에 매번 같은 배경을 설명하는 대신, 내 PC 작업 폴더 안에서 에이전트와 함께 일하며 결과물과 업무 기준을 차곡차곡 쌓습니다.

### 5가지 핵심 실무

| 순서 | 실무 영역 | 쉽게 설명하면 | 주요 폴더 |
| :-: | :--- | :--- | :--- |
| **01** | **만들기 (Build)** | 별도 서버나 복잡한 설치 없이 브라우저 더블클릭으로 열리는 단일 파일(`HTML/CSS/JS`) 미니 계산기 · 시뮬레이터 · 점검표를 만듭니다. 고치기 전 Git 세이브포인트를 남겨 화면이 깨져도 1초 만에 되돌립니다. | `playground/` |
| **02** | **분석하기 (Analyze)** | `imports/`에 넣은 엑셀 · CSV 원본은 절대 수정하지 않고(읽기 전용) `uv` Python 스크립트로 병합 · 집계합니다. 채팅창 암산 대신 **`[원본 유효 행 수 == 결과 행 수]`**와 **`[원본 합계 금액 == 결과 합계 금액 (차액 0원)]`**을 자동 검산한 뒤 `exports/`에 저장합니다. | `imports/` → `exports/` |
| **03** | **조사 · 지식화 (Research & Knowledge)** | 공고 · 규정 · 시장 조사 내용에 출처 원문(`문서명 · 쪽수 · 조항 · URL`)을 반드시 붙이고 `kb/` 지식함에 구조화해 쌓아 둡니다. 다음 날 새 대화를 열어도 에이전트가 내 지식함을 먼저 읽어 맥락을 이어갑니다. | `kb/`, `archive/` |
| **04** | **반복 줄이기 (Automate)** | 두 번 이상 검증된 반복 절차는 `.agents/skills/`에 재사용 매뉴얼(스킬)로 묶어 한 줄 지시로 실행합니다. 읽기 · 조회 · 초안은 자율로 맡기고, 원본 수정 · 외부 발송 · 실운영 DB 변경 · 결제 · 원격 전송은 반드시 사람이 최종 승인합니다. | `.agents/skills/` |
| **05** | **분업 지휘하기 (Orchestrate)** | 요구사항이 모호하면 에이전트가 먼저 **최대 3개 역질문**으로 기준을 확인한 뒤 `1장 기획서`와 합격 기준표(체크리스트)를 세우고, 조사 · 작성 · 검수 역할을 나눠서 진행합니다. | `kb/`, `exports/` |

### 6개 보편 직무 적용 지도

모든 기능을 한 번에 쓸 필요는 없습니다. 내 직무에서 가장 자주 막히는 업무 2~3가지부터 조합해 시작하세요.

| 보편 직무 영역 | 대표 반복 병목 | 주요 조합 | 내 폴더에 남는 대표 산출물 |
| :--- | :--- | :--- | :--- |
| **기획 · 전략 · PM** | 대용량 공고 · 보고서 검토, 부서별 진행 현황 취합 | 분석 + 지식화 + 분업 | 핵심 조건 비교표 · 주간 현황 점검기 · 감수 흐름 |
| **영업 · 사업개발** | 고객사 사전 조사, 조건별 견적 계산, 미팅 이력 누락 | 만들기 + 지식화 + 분업 | 단가 · 마진 시뮬레이터 · 고객사 브리핑 지식함 |
| **마케팅 · 홍보** | 경쟁사 반복 조사, 성과 시트 취합, 채널별 링크 정리 | 분석 + 지식화 + 자동화 | 실적 추이 웹 리포트 · 경쟁사 동향함 · 링크 생성기 |
| **운영 · 고객지원** | 일일 문의 · 요청 분류, 반복 안내 작성, 매뉴얼 검색 | 자동화 + 만들기 + 지식화 | 일일 문의 분류 브리프 · 회신 조립기 · 기준 정리함 |
| **재무 · 인사 · 경영지원** | 다중 거래처 정산 대조, 증빙 검토, 사내 규정 질의 | 분석 + 지식화 + 자동화 | 거래처 정산 대사표(합계 검산) · 사내 규정 정리함 |
| **연구개발 · 디자인 (심화)** | 사내 도구 요청 대기, 반복 구현, 명세 · 검증 누락 | 분업 + 만들기(확장) + 연결 | 명세 분해 · 자동 검증 게이트 · 템플릿 사내 웹 도구 |

---

## 2. 5분 시작하기

### 1단계: 내 작업장 만들기

#### 방법 A: 비개발자 원샷 시작 — 에이전트에게 전부 맡기기 (추천)

- **사전 준비**: `OneDrive` · `iCloud` · `Dropbox` 밖의 빈 로컬 폴더(예: `~/workspace` 또는 `C:\work`)를 만들어 에이전트(`Claude Code` · `Antigravity` · `Codex`)에서 여세요.
- **현실 관문 안내**: 도구 미설치 시 OS 확인 팝업(macOS `xcode-select`/비밀번호, Windows UAC)이나 상위 폴더 접근 승인 팝업이 뜨면 1회 확인 · 허용만 클릭하면 됩니다(공개 저장소라 GitHub 로그인 불필요).
- **복붙용 초기화 프롬프트**: 에이전트 채팅창에 아래 문장을 그대로 복사해 붙여넣으세요.

```text
나는 비개발자라서 터미널 명령어를 직접 치기 어려워. 현재 열려 있는 이 폴더 안에서 아래 순서대로 초기 설정을 대신 진행해 줘.
1. 내 PC 운영체제(macOS/Windows)와 현재 폴더가 OneDrive/iCloud/Dropbox 동기화 경로 밖의 안전한 로컬 경로인지 확인해 줘.
2. git, uv, node, pnpm 설치 여부를 확인하고, 없는 도구가 있다면 공식 비관리자 방법으로 설치한 뒤 셸을 다시 열지 않아도 바로 실행되도록 절대 경로나 PATH를 확인해 줘(관리자 팝업이나 확인이 꼭 필요할 때만 멈춰서 내게 알려줘).
3. https://github.com/MaskitOfficial/workshop-desk-template 를 현재 폴더의 workshop-desk-template 하위 폴더로 git clone 해 줘.
4. 다운로드된 workshop-desk-template/.agents/skills/setup-desk/SKILL.md를 읽고 Act 1 읽기 전용 사전 진단(--preflight)을 실행해 줘. 단, 내 개인 작업장(../<이름>-desk 등)은 임의로 생성하지 말고, 이름·직무·핵심 반복 업무를 나에게 물으면서 대화를 시작해 줘.
개발 용어는 최대한 피하고 쉬운 한국어로 진행해 줘.
```

<details><summary><strong>방법 B: 직접 명령어 입력해서 시작하기 (Step 1~3 · 개발자/수동 설치)</strong></summary>

#### Step 1. 4대 도구 설치 및 버전 확인 (`git` · `uv` · `node` · `pnpm`)

세이브포인트(`git`), Python 스크립트 실행(`uv`), 웹 도구 · 스킬 설치(`node`, `pnpm`)에 필요한 4가지 도구를 설치합니다.

**Windows 10/11 (PowerShell)**
```powershell
winget install --id Git.Git -e --source winget
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
winget install --id OpenJS.NodeJS.LTS -e --source winget
winget install --id pnpm.pnpm -e --source winget
# winget 사용이 어려운 경우 pnpm 대체 설치:
# npm install -g pnpm
# 또는 powershell -ExecutionPolicy ByPass -c "irm https://get.pnpm.io/install.ps1 | iex"
```

**macOS (Terminal)**
```bash
xcode-select --install 2>/dev/null || true
brew install git uv node pnpm
# Homebrew를 쓰지 않는 경우 uv 단독 설치:
# curl -LsSf https://astral.sh/uv/install.sh | sh
```

**버전 확인** *(설치 직후 PowerShell 또는 Terminal 창을 한 번 닫고 다시 연 뒤 실행하세요)*:
```bash
git --version && uv --version && node --version && pnpm --version
```

#### Step 2. 로컬 전용 폴더에 내려받기 (`git clone` · `Use this template` · `Download ZIP` 모두 지원)

> **[중요] OneDrive · iCloud Drive · Dropbox · Google Drive 동기화 폴더 안에 두지 마세요.**
> 클라우드 동기화 폴더 안에서 Git 저장소와 작업 파일을 쓰면 `.git` 파일 잠금 충돌, 실행 지연, 로컬 민감 파일의 의도치 않은 클라우드 업로드 위험이 발생합니다.

아래 권장 로컬 전용 경로에 `workshop-desk-template`을 내려받습니다:
- **Windows 10/11**: `C:\workspace\workshop-desk-template` *(이후 옆 폴더 `C:\workspace\<name>-desk` 자동 생성)*
- **macOS**: `~/workspace/workshop-desk-template` *(이후 옆 폴더 `~/workspace/<name>-desk` 자동 생성)*

- **방식 1 (`git clone` 권장)**:
  ```bash
  # Windows (PowerShell): mkdir C:\workspace -Force; cd C:\workspace
  # macOS (Terminal):     mkdir -p ~/workspace && cd ~/workspace

  git clone https://github.com/MaskitOfficial/workshop-desk-template.git
  cd workshop-desk-template
  ```
- **방식 2 (`Use this template`)**: GitHub 저장소 상단의 **"Use this template"** 버튼으로 내 계정에 복제한 뒤 위 로컬 전용 경로에 `git clone`합니다.
- **방식 3 (`Download ZIP`)**: GitHub **"Code → Download ZIP"**으로 내려받아 위 로컬 전용 경로에 압축을 풉니다 (심볼릭 링크 `0`건이며 `.git/` 폴더가 없어도 사전 진단과 `../<name>-desk` 생성을 그대로 지원합니다).

#### Step 3. 에이전트 열고 첫 인사하기 → `../<name>-desk` 자동 생성

`workshop-desk-template` 폴더에서 선호하는 에이전트를 실행합니다:

```bash
# Claude Code
claude

# Antigravity (또는 앱에서 workshop-desk-template 폴더 열기)
agy .

# OpenAI Codex CLI (상위 폴더에 ../<name>-desk를 만들기 위해 --add-dir .. 권장)
codex --add-dir ..
```

에이전트가 열리면 아래 문장을 그대로 붙여넣어 보냅니다:

```text
안녕! 내 데스크 셋업 시작해줘.
```

에이전트는 [`.agents/skills/setup-desk/SKILL.md`](.agents/skills/setup-desk/SKILL.md) 절차에 따라 3단계 인터뷰를 진행합니다:
1. **1단계 (환경 점검)**: 템플릿 원본을 건드리지 않고 4대 도구와 저장 경로를 읽기 전용으로 진단합니다.
2. **2단계 (5문항 인터뷰)**: 새 작업장 이름(`<name>-desk`), 호칭, 직무 영역, 핵심 반복 업무 · 첫 트랙, 주요 입력 · 산출물을 한 번에 묻습니다.
3. **3단계 (독립 작업장 자동 생성)**: 상위 폴더에 `../<name>-desk`를 생성하고 OS 네이티브 링크, 초기 `kb/` 지식함, 보안 훅, 첫 Git 커밋까지 자동으로 마무리합니다.

*(터미널에서 직접 생성할 경우)*:
```bash
uv run --script scripts/check_desk.py --preflight
uv run --script scripts/provision_desk.py \
  --slug minsu-desk \
  --owner "김민수" \
  --role "재무 · 인사 · 경영지원" \
  --workflows "월간 거래처 정산 대사, 사내 규정 질의" \
  --outputs "엑셀/CSV 원본 -> 합계 검산 대사표 + 웹 리포트" \
  --track-slug monthly-settlement \
  --track-title "월간 거래처 정산 대사" \
  --track-summary "다중 거래처 정산 내역 병합 및 행 수·합계 금액 0원 차액 자동 검산 트랙."
```

</details>

### 2단계: 새 작업장(`../<name>-desk`)으로 창 전환

> **[필수] 방법 A · B 어느 쪽으로 만들었든 생성이 끝나면 `workshop-desk-template` 세션(창)을 닫고, 새로 만들어진 `../<name>-desk` 폴더에서 새 에이전트 세션을 열어 실무를 시작하세요.**

- **GUI 앱 전환 (추천)**: VS Code 또는 Antigravity 앱 상단 메뉴 `File -> Open Folder...` (`파일 -> 폴더 열기`)에서 새로 생성된 `<name>-desk` 폴더를 선택합니다.
- **터미널 전환**:
  ```bash
  # macOS (Terminal)
  cd ../<name>-desk && claude   # 또는: agy ../<name>-desk / codex / code ../<name>-desk

  # Windows (PowerShell)
  cd ..\<name>-desk; claude     # 또는: agy ..\<name>-desk / codex / code ..\<name>-desk
  ```
- **Codex 참고**: 새 작업장 `../<name>-desk`로 이동한 뒤에는 `--add-dir ..` 없이 일반 `codex` 명령으로 실행합니다.

---

## 3. 기존 작업장 업데이트

이미 생성해 사용 중인 `../<이름>-desk`에 최신 템플릿 개선 사항을 반영할 때 사용합니다. 기존 `kb/` · `archive/` · `.env` · `playground/` · 커스텀 규칙과 스킬은 0바이트 보존(변경 0건)하며, 수정 전 자동 백업 태그(`pre-upgrade-*`)를 먼저 만들어 언제든 1초 만에 되돌릴 수 있습니다.

### 비개발자 원샷 업데이트 프롬프트 (복붙 1번 · 추천)

상위 폴더 또는 기존 작업장 폴더에서 에이전트를 열어 아래 문장을 그대로 붙여넣으세요 — 상위 폴더 접근 승인 팝업이 뜨면 1회 허용만 클릭하면 됩니다.

```text
내 개인 작업장을 최신 버전으로 업데이트해 줘. 터미널 명령어는 네가 대신 실행해 줘.
1. 현재 폴더(또는 바로 옆 폴더)의 workshop-desk-template 폴더에서 git pull로 최신 버전을 받아 줘(없거나 지웠다면 내 작업장 폴더 바로 옆에 https://github.com/MaskitOfficial/workshop-desk-template 를 새로 clone해 줘).
2. 최신화된 workshop-desk-template/.agents/skills/update-desk/SKILL.md와 CHANGELOG.md를 읽고, 내 기존 작업장 폴더를 찾아 사전 백업 -> 개선점 자동 반영 -> 안전 검증 -> 로컬 커밋까지 중간에 묻지 말고 한 번에 끝내 줘.
3. 기존 kb/, archive/, .env, playground/, 내가 추가한 규칙과 스킬은 절대 건드리지 말고, 끝나면 무엇이 바뀌었는지와 되돌리기 방법만 쉬운 한국어 3~5줄로 알려줘.
```

<details><summary><strong>직접 진행하기 (3단계) & 1초 되돌리기 명령</strong></summary>

1. **`workshop-desk-template` 최신화**: 템플릿 폴더에서 `git pull`을 실행하거나 GitHub에서 새 ZIP을 내려받아 압축을 풉니다.
2. **템플릿 폴더에서 에이전트 열기**: `workshop-desk-template` 폴더에서 `claude`, `agy .`, 또는 `codex --add-dir ..`(상위 폴더 쓰기 허용)로 세션을 엽니다.
3. **한 줄로 원샷 업데이트 요청**: 아래 문장을 보내면 사전 백업 태그 생성, 변경 이식, 검증, 로컬 커밋까지 자동으로 완결합니다.
   ```text
   내 ../<이름>-desk를 최신 버전으로 업데이트해 줘.
   ```
- **1초 되돌리기**: 업데이트 결과가 마음에 들지 않으면 대상 작업장에서 직전 백업 태그로 즉시 복구할 수 있습니다:
  ```bash
  cd ../<이름>-desk
  git reset --hard pre-upgrade-YYYYMMDD-HHMMSS
  uv run --script scripts/sync_desk.py --heal-links
  ```

</details>

---

## 4. 첫날 바로 따라 해보는 실전 요청 5선

새 작업장 `../<name>-desk`를 열었다면 아래 5가지 프롬프트 중 내 업무와 가장 가까운 것부터 복사해 바로 시도해 보세요.

1. **만들기 (`playground/` 단일 HTML 미니 도구)**
   ```text
   단가, 수량, 할인율, 부가세 포함 여부를 입력하면 공급가액·부가세·총액과 마진율을 즉시 계산하고
   결과를 표로 복사할 수 있는 단일 HTML 도구를 playground/quote-calculator.html로 만들어 줘.
   브라우저 더블클릭만으로 열리게 만들고, 완료되면 로컬 Git 세이브포인트로 커밋해 줘.
   ```

2. **분석하기 (`imports/` CSV · 엑셀 합계 검산 분석)**
   ```text
   imports/ 폴더에 넣어둔 정산(또는 매출) CSV/엑셀 파일을 분석해 줘.
   원본 파일은 절대 수정하지 말고 uv Python 스크립트로 거래처별·월별 집계를 계산한 뒤,
   [원본 유효 행 수 == 결과 행 수]와 [원본 합계 금액 == 결과 합계 금액(차액 0원)]을 검산해서
   결과 요약표와 HTML 리포트를 exports/에 저장해 줘.
   ```

3. **조사 · 지식화 (`kb/` 출처 기반 지식 축적)**
   ```text
   imports/에 넣어둔 규정(또는 공고) 문서에서 핵심 조건, 기한, 예외 조항을 정리해 줘.
   모든 수치와 조항에 원문 출처(문서명·쪽수·조항)를 붙여서 kb/references/에 OKF v0.3 형식으로 저장하고,
   index.md와 kb/log.md까지 갱신한 뒤 validate.py kb --strict 검증을 통과시켜 로컬 Git에 커밋해 줘.
   ```

4. **반복 줄이기 (검증된 절차 스킬화)**
   ```text
   방금 진행한 리포트 집계 및 검산 절차를 다음 주에도 한 줄 지시로 반복할 수 있게
   .agents/skills/weekly-report/SKILL.md 스킬로 만들어 줘.
   단, 원본 파일 수정이나 외부 발송 전에는 반드시 내 최종 승인을 묻는 규칙을 포함해 줘.
   ```

5. **분업 지휘하기 (역질문 기반 기획서 분업)**
   ```text
   다음 달 신규 캠페인(또는 프로젝트) 1장 기획서를 작성하려 해.
   바로 본문을 쓰지 말고, 먼저 빠진 기준을 최대 3개의 역질문으로 확인해 줘.
   내 답변을 받은 뒤 1장 기획서와 합격 기준표(체크리스트)를 세우고, 조사·작성·검수 순서대로 진행해 줘.
   ```

---

## 5. 내 작업장 이해하기와 확장 로드맵

### 왜 폴더가 2개 생기나요?

```text
workspace/
├── workshop-desk-template/     # [불변 원본 템플릿] 도장 틀 역할 (수정 없이 보관 · 업데이트 전용)
└── minsu-desk/                 # [내 실전 작업장] 매일 일하고 지식을 쌓는 나만의 독립 폴더
```

- **`workshop-desk-template` (원본 템플릿)**: 새 작업장을 찍어내는 깨끗한 원본 틀입니다. 셋업 과정에서 한 줄도 수정되지 않으며, 나중에 새 작업장이 더 필요하거나 최신 템플릿을 받을 때만 사용합니다.
- **`../<name>-desk` (내 작업장)**: 내 이름 · 직무 · 업무 규칙 · 지식함이 들어가는 독립 폴더입니다. 원본 템플릿과 완전히 분리된 새 Git 저장소로 만들어지므로 내 자료가 원본에 섞일 걱정이 없습니다.
- *(OS 링크와 Git 설정의 세부 동작 원리는 아래 `7. 기술 참고 및 라이선스`에서 확인할 수 있습니다.)*

### 4대 영구 폴더 자산 & 지식함 핵심 원칙

| # | 영구 폴더 자산 | 저장 위치 | 쉽게 이해하는 역할 |
| :-: | :--- | :--- | :--- |
| **01** | **작업장 규칙서** | `AGENTS.md` | 내 직무 프로필, 검산 기준, 금지선, 역질문 원칙을 고정해 두는 작업장 헌법 |
| **02** | **재사용 업무 매뉴얼** | `.agents/skills/` | 검증된 반복 업무 절차를 모아 둔 스킬 창고 (새 작업장에서는 3대 에이전트가 실시간 공유) |
| **03** | **업무 지식함 & 아카이브** | `kb/`, `archive/` | 출처 · 신뢰도 · 목차(`index.md`) · 변경 이력(`log.md`)이 누적되는 장기 기억과 실행 기록 보관함(`archive/{runs,logs}/`) |
| **04** | **실습 · 원본 · 출고 공간** | `playground/`, `imports/`, `exports/` | 단일 HTML 도구 실험(`playground/`), 읽기 전용 원본 보관(`imports/`), 최종 리포트 출고(`exports/`) |

지식함(`kb/`) 문서는 성격에 따라 아래 원칙으로 관리해 기록 유실과 파편화를 막습니다:
- **`evidence` (불변 원천)**: `kb/tracking/` 일자별 스냅샷 · 회의록 · 감사 기록 같은 1차 원천 문서는 임의로 요약 · 압축하거나 본문을 삭제하지 않고 원문 그대로 보존합니다 (`pre-commit`이 무단 삭제를 자동 차단).
- **`synthesis` (5-섹션 허브)**: `kb/tracks/<슬러그>/overview.md` 같은 현황 요약 허브만 미보존 원천을 세부 노트나 `archive/`에 먼저 분리한 뒤, 고정 5개 섹션(`Current Status` · `Canonical Links & Metrics` · `Active Workstreams` · `Key Decisions` · `Next Actions`)을 최신 사실 기준으로 깔끔하게 덮어씁니다.
- **자율 반영 3단 경계 (`Act First`) & `MEMORY.md` 이중 저장 방지**: 확정된 현황 · 의사결정 · 완료된 결과는 되묻지 않고 `kb/`에 즉시 반영(`Act First`)하고, 미확정 논의 · 초안은 응답 끝에 반영을 제안하며, 단순 질의는 기록에서 제외합니다(미확정 안건도 대화 중 최종 확정되면 즉시 반영 대상으로 전환). 또한 재사용 업무 지식은 `kb/`로 일원화해 Claude Code 내부 `MEMORY.md`에 분산 · 중복 저장하지 않습니다.

### 안심하고 쓰는 보안 이중 잠금

API 키나 민감한 원본 자료가 실수로 에이전트 대화나 Git 저장소에 유출되지 않도록 3중 잠금이 기본 장착되어 있습니다:
1. **`.gitignore` (저장소 제외)**: `.env`, 비밀키(`*.pem`, `*.key`), 로컬 MCP 설정, `imports/` 원본 자료는 Git 추적에서 자동 제외됩니다.
2. **`pre-commit` 훅 (커밋 전 자동 검사)**: `.env` 실제 값, 주요 API 토큰 패턴, 주민등록번호 패턴, `evidence` 원천 문서 무단 삭제가 감지되면 로컬 커밋을 즉시 차단합니다.
3. **`.claude/settings.json` (20개 차단 규칙)**: 에이전트가 `.env` · 비밀키 · 로컬 MCP 설정 파일을 직접 읽거나 쓰지 못하도록 20개 `permissions.deny` 규칙으로 잠급니다 (빈칸 양식 `.env.example`만 참조 가능).
- **개인정보 사전 열 삭제(`Drop`)**: 해외 서버 기반 AI에는 `개인정보보호법 제28조의8(국외 이전)`을 피하기 위해 분석에 불필요한 개인정보 열을 사전에 삭제한 사본만 `imports/`에 투입하세요.

### (선택) 외부 도구(MCP) 연결이 필요할 때

- **처음에는 MCP 0개로 가볍게 시작하세요.** 로컬 파일 분석, 단일 HTML 도구 제작, `kb/` 지식함 축적만으로도 첫 주 실무를 충분히 소화할 수 있습니다.
- 추후 Notion · Slack · Brave Search 등 외부 도구 연결이 필요해지면 두 가지 방법 중 편한 방식을 선택하세요:
  - **3대 에이전트 공통 토큰 연동**: 내 작업장(`../<name>-desk`)의 로컬 `.env` 파일에 사람이 직접 토큰을 입력한 뒤 `uv run --script scripts/sync_desk.py`를 실행하면 `.agents/mcp_config.json`, `.mcp.json`, `.codex/config.toml`이 자동 생성됩니다 (모두 Git 제외).
  - **Claude Code 원격 OAuth 연동**: 별도 토큰 발급 없이 `claude mcp add` 명령으로 원격 MCP 서버에 브라우저 OAuth 로그인으로 바로 연결할 수도 있습니다.

### 노트북 ↔ 사무실 PC 동기화 (Private GitHub)

생성된 `../<name>-desk`는 템플릿 `origin` 연결이 전혀 없는 깨끗한 독립 저장소입니다. 여러 PC에서 이어 쓰고 싶다면 본인 또는 조직 전용 **Private(비공개) GitHub 저장소**를 연결하세요 (`.env`, 비밀키, `imports/` 원본은 자동 제외).

```bash
# 1번째 PC (../<name>-desk 내부)
git remote add origin https://github.com/<내-계정>/<name>-desk.git
git push -u origin main

# 2번째 PC (로컬 전용 경로에 복제 후 1회 초기화)
git clone https://github.com/<내-계정>/<name>-desk.git
cd <name>-desk
uv run --script scripts/sync_desk.py --init
uv run --script scripts/check_desk.py
```

- `.git/hooks/pre-push` 훅은 실수로 `workshop-desk-template` 원본 저장소에 푸시하는 것만 막아 주며, 본인 전용 Private 저장소 푸시는 정상 허용합니다.

### 3단계 실무 성장 로드맵

- **`STAGE 01 · 개인 Agentic Workspace 자립`** *(현재 템플릿)*:
  `../<name>-desk`에 작업장 규칙서(`AGENTS.md`), 재사용 매뉴얼(`.agents/skills/`), 업무 지식함(`kb/`), 보안 · 검증 안전망(`scripts/`)을 갖추고 5가지 핵심 실무를 스스로 운영합니다.
- **`STAGE 02 · Software Factory 정착`**:
  즉흥 지시를 넘어 `역질문 인터뷰 → 명세서(Spec) · 단위 과업 분해 → 격리 구현 · 병렬 실행 → 자동 검증 게이트 · 클린룸 감수` 공정으로 결과물 품질을 안정화합니다. `../<name>-desk`에서는 `.claude/skills`가 OS 네이티브 링크로 실시간 연결되어 있으므로, 커뮤니티/표준 스킬을 추가하면 수동 미러링 없이 3대 에이전트에 즉시 반영됩니다:
  ```bash
  npx skills@latest add mattpocock/skills
  ```
- **`STAGE 03 · Multi-Workspace 지휘`**:
  내 개인 작업장을 **본부 워크스페이스(`HQ: What & Why` — 통합 맥락 · 지식함 · 목표 명세)**로 두고, 제품/웹 · 문서 · 데이터별 **전문 실행 워크스페이스(`Target Workspaces: How`)**를 분리 · 지휘합니다. 단일 파일 `playground/` 실험을 넘어 독립 형제 프로젝트(`../<slug>`)로 확장하거나 기존 외부 폴더의 하네스를 정비할 때 내장된 선택형 [`build-harness`](.agents/skills/build-harness/SKILL.md) 스킬(`verify_harness.py`)을 사용합니다.

---

## 6. 자주 묻는 질문 (FAQ)

**Q1. OneDrive · iCloud · Dropbox · Google Drive 폴더 안에 작업장을 두면 왜 안 되나요?**
클라우드 동기화 프로그램이 `.git` 내부 파일을 실시간으로 잠가 커밋 충돌과 심한 지연을 유발하고, 로컬에만 있어야 할 `.env`나 `imports/` 원본 자료가 의도치 않게 클라우드에 올라갈 수 있습니다. `C:\workspace` 또는 `~/workspace` 같은 로컬 전용 경로를 사용하세요.

**Q2. GitHub에서 Download ZIP으로 압축을 풀었는데 폴더가 2겹으로 생겼어요.**
압축 해제 도구에 따라 `workshop-desk-template-main/workshop-desk-template-main/`처럼 같은 폴더가 두 겹 중첩될 수 있습니다. `AGENTS.md`와 `scripts/`가 바로 보이는 안쪽 폴더를 꺼내 `C:\workspace\workshop-desk-template` (또는 `~/workspace/workshop-desk-template`)에 두고 진행하세요.

**Q3. Codex CLI에서는 왜 `codex --add-dir ..`로 실행해야 하나요?**
Codex CLI의 기본 쓰기 샌드박스(`workspace-write`)는 현재 열린 폴더 바깥 쓰기를 차단합니다. 초기 셋업 시에는 템플릿 폴더 바깥인 상위 폴더에 `../<name>-desk`를 새로 만들어야 하므로 `--add-dir ..` 옵션을 붙여 열면 권한 거부 없이 바로 생성됩니다. 새 작업장으로 이동한 뒤에는 일반 `codex` 명령을 쓰면 됩니다.

**Q4. 새 작업장을 만들었는데 `.mcp.json`이나 `.agents/mcp_config.json` 파일이 안 보여요.**
정상입니다. 처음에는 외부 도구 0개로 가볍게 시작하도록 설계되어 있어, `.env`에 실제 API 토큰이 비어 있으면 빈 MCP 설정 파일을 만들지 않습니다. 나중에 `.env`에 토큰을 채우고 `uv run --script scripts/sync_desk.py`를 실행하면 필요한 설정 파일이 자동으로 생성됩니다.

**Q5. `git commit`을 실행했는데 `pre-commit`이 커밋을 막았어요.**
터미널에 출력된 차단 사유에 따라 조치하면 됩니다:
- **비밀키 / `.env` 값 / 주민등록번호 감지**: 해당 문자열이나 파일을 제거한 뒤 다시 `git add`하세요.
- **`kb/` OKF 검증 오류**: `uv run --script .agents/skills/okf-generate/scripts/validate.py kb --strict`로 누락된 `index.md` 항목이나 메타데이터를 확인해 보완하세요.
- **`EVIDENCE BLOCKED` (`evidence` 문서 삭제 차단)**: `kb/tracking/` 같은 1차 원천 문서를 과도하게 줄였을 때 발생합니다. 원문을 복원하거나 세부 노트로 분리하세요.
- **`kb/log.md` 항목 길이 초과 (`200자` 초과 차단 / `120자` 초과 경고)**: 변경 이력 1줄 요약을 짧게 줄인 뒤 다시 스테이징하세요.
- **Factory 스킬 미러 불일치** *(템플릿 자체 수정 시)*: `uv run --script scripts/sync_desk.py` 실행 후 `.agents/skills/`와 `.claude/skills/`를 함께 스테이징하세요.

**Q6. 작업장 폴더 위치를 옮겼거나 편집기 저장 후 `CLAUDE.md` / `.claude/skills` 링크가 풀렸어요.**
내 작업장(`../<name>-desk`) 안에서 아래 명령을 실행하면 OS 네이티브 링크와 4개 Git 훅이 자동으로 복구됩니다 (양쪽 파일이 서로 다르게 수정된 충돌 시에는 덮어쓰지 않고 안내합니다):
```bash
uv run --script scripts/sync_desk.py
uv run --script scripts/check_desk.py
```

---

## 7. 기술 참고 및 라이선스

### Factory Mode vs Active Desk Mode 비교

| 구분 | `workshop-desk-template` (Factory Mode) | `../<name>-desk` (Active Desk Mode) |
| :--- | :--- | :--- |
| **역할** | 개인 작업장을 생성하는 **불변 템플릿 원본** (온보딩 중 변경 0건) | 매일 실무와 지식을 축적하는 **내 전용 독립 작업장** |
| **Git 저장소** | 원본 템플릿 유지 (`.env` 미생성, `setup-desk` 보존) | 새 `git init -b main` (템플릿 이력 · `origin` 0건, 미설정 시 로컬 `user.name`/`email` 자동 보완) |
| **`.claude/skills`** | `.agents/skills/`의 바이트 동일 **물리 미러** (`0` 심볼릭 링크) | **OS 네이티브 라이브 링크** (macOS 심볼릭 링크 / Windows NTFS Directory Junction, `.gitignore` 제외 → 수동 동기화 불필요) |
| **`CLAUDE.md`** | 일반 파일 `@AGENTS.md` (`100644`, `0` 심볼릭 링크) | **OS 네이티브 라이브 링크** (macOS 심볼릭 링크 / Windows NTFS Hardlink) + Git `HEAD` `@AGENTS.md` (`--skip-worktree`) + 4개 Git 훅 자동 복구(Auto-Heal) |
| **설계 이유** | Windows 비관리자 `.zip` 압축 해제나 `git clone` 직후 1턴에 깨진 링크 없이 바로 기동 | 실무 중 스킬 · 규칙서를 수정할 때 수동 동기화 없이 3대 에이전트에 즉시 반영 & 2번째 PC `git clone` 즉시 호환 |

### 템플릿 디렉토리 구조

```text
workshop-desk-template/
├── README.md                                 # v1.2.0 입문 가이드 · 5분 시작하기 · 업데이트 · 기술 참고
├── CHANGELOG.md                              # 에이전트 판별·이식용 구조화 버전 변경 이력 (v1.1.0~v1.2.0)
├── LICENSE                                   # Apache License 2.0 (Copyright 2026 Maskit Inc.)
├── AGENTS.md                                 # 불변 팩토리 부트스트랩 규칙서
├── CLAUDE.md                                 # Claude Code 진입 파일 (정확히 @AGENTS.md 일반 파일)
├── .gitattributes                            # UTF-8 / LF 크로스플랫폼 줄바꿈 강제
├── .gitignore                                # .env, 키 파일, 로컬 MCP 설정, imports/* 원천 제외
├── .env.example                              # 로컬 시크릿 빈칸 템플릿
├── .okf-garden.yaml                          # OKF v0.3 가드닝·불변성 정책 설정
├── .github/
│   └── workflows/
│       └── ci.yml                            # macOS + Windows 크로스플랫폼 클린룸 E2E 검증 CI
├── .claude/
│   ├── settings.json                         # Credential Dual Lock (20-rule permissions.deny, .env.example 허용)
│   └── skills/                               # Factory Mode 전용 물리 미러 (무심볼릭)
├── .agents/
│   ├── mcp_config.json.example               # 선택형 MCP 설정 예시 (Antigravity/Claude 공용)
│   └── skills/                               # 재사용 업무 매뉴얼 정본 (SSoT)
│       ├── okf-consume/                      # OKF v0.3 지식 조회 · 신뢰도/신선도 스캔 (scan.py)
│       ├── okf-generate/                     # OKF v0.3 지식 생성 · 엄격 검증 (validate.py --strict)
│       ├── okf-garden/                       # OKF v0.3 건강 진단 · 손실 검증 · 안전 이관 (audit_okf.py, move_okf.py)
│       ├── build-harness/                    # 선택형 형제 서브 워크스페이스(../<slug>) 하네스 구축 · 검증 (verify_harness.py)
│       ├── setup-desk/                       # 3-Act 불변 팩토리 오리엔테이션 + seeds/
│       │   ├── SKILL.md
│       │   └── seeds/
│       │       ├── AGENTS-template.md        # <name>-desk용 개인화 AGENTS.md 시드
│       │       └── README-desk-template.md   # <name>-desk용 개인화 README.md 시드
│       └── update-desk/                      # 기존 작업장(../<slug>-desk) 무스크립트 원샷 자율 업데이트 (팩토리 전용)
│           └── SKILL.md
├── .codex/
│   └── config.toml.example                   # 선택형 Codex CLI MCP 설정 예시
├── playground/                               # 단일 파일 미니 웹 도구 실험 공간
├── imports/                                  # 외부 원본 파일 (Read-Only, Git 제외)
├── exports/                                  # 최종 공유용 리포트 · 산출물 출력 공간
├── archive/                                  # Layer 2 외부 아카이브 (runs/: 실행 명세, logs/: 로테이션 로그)
├── kb/                                       # OKF v0.3 지식함 골격
└── scripts/
    ├── provision_desk.py                     # v1.2.0 형제 작업장(../<slug>-desk) 독립 생성기 (+ template-origin.json)
    ├── sync_desk.py                          # 듀얼 모드 동기화기 (Factory 미러 / Active OS 링크+Auto-Heal)
    ├── check_desk.py                         # 듀얼 모드 환경 · 링크 · 보안 · OKF v0.3 진단기 (+ --preflight)
    └── hooks/
        ├── pre-commit                        # POSIX sh 커밋 전 자동 링크 복구 · 보안 · OKF · Loss-Check 훅
        ├── pre-push                          # POSIX sh 템플릿 원본 푸시 차단 (개인 Private 허용) 훅
        ├── post-checkout                     # POSIX sh 체크아웃 후 OS 링크 · --skip-worktree 자동 유지 훅
        └── post-merge                        # POSIX sh 머지/풀 후 OS 링크 · --skip-worktree 자동 유지 훅
```

### 점검 명령어 치트시트

```bash
# 1. Act 1 읽기 전용 사전 진단 (템플릿 원본 수정 없음)
uv run --script scripts/check_desk.py --preflight

# 2. 템플릿 전체 환경 · 무심볼릭 · 보안 · OKF v0.3 자가 진단
uv run --script scripts/check_desk.py

# 3. 템플릿 유지보수 시 스킬 물리 미러 동기화 및 정합성 검증
uv run --script scripts/sync_desk.py
uv run --script scripts/sync_desk.py --check-only

# 4. 지식함(kb/) OKF v0.3 엄격 검증 · 개념 스캔 · 건강 감사 · 손실 검증
uv run --script .agents/skills/okf-generate/scripts/validate.py kb --strict
uv run --script .agents/skills/okf-consume/scripts/scan.py kb
uv run --script .agents/skills/okf-garden/scripts/audit_okf.py kb --strict
uv run --script .agents/skills/okf-garden/scripts/audit_okf.py kb --loss-check --base HEAD

# 5. 워크스페이스 하네스 읽기 전용 진단
uv run --script .agents/skills/build-harness/scripts/verify_harness.py --diagnose .
```

### 라이선스 (License)

`workshop-desk-template`은 [`Apache License 2.0`](./LICENSE) (`Copyright 2026 Maskit Inc.`) 라이선스 하에 배포됩니다.

- 본 템플릿의 소스 코드 · 스크립트 · 문서 골격은 Apache License 2.0 조건에 따라 자유롭게 사용, 수정 및 배포할 수 있습니다.
- Apache License 2.0 제6조(`Section 6. Trademarks`)에 따라, 출처 표시에 필요한 통상적이고 합리적인 범위를 넘어 `Maskit` / `마스킷` 상호, 상표, 서비스표 및 로고에 대한 사용 권한은 부여되지 않습니다(상표권 유보).
