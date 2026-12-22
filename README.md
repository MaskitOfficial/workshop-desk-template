# `workshop-desk-template` v1.1.0

**특정 AI 도구나 모델이 바뀌어도 내 PC 폴더에 자산이 남는 개인 Agentic Workspace 불변 팩토리 스타터 템플릿**

`workshop-desk-template` v1.1.0은 Windows 10/11과 macOS에서 동일하게 작동하며 **`Claude Code` · `Antigravity` · `Codex`** 3대 에이전트를 지원하는 **`STAGE 01` 불변 템플릿 팩토리(Immutable Factory Spawner)**입니다. 템플릿 원본은 한 줄도 건드리지 않은 채 상위 폴더에 나만의 독립 작업장(`../<name>-desk`)을 자동 생성합니다.

> 공개 실무 교본 『AI에게 일 맡기는 법』 (5부 16챕터 오픈 실무 웹 핸드북): **https://ax.maskit.co.kr/handbook/**

---

## 1. 2계층 아키텍처: 불변 템플릿 팩토리 → 형제 작업장 (`../<name>-desk`)

```text
workspace/
├── workshop-desk-template/     # [불변 팩토리] 읽기 전용 원본 템플릿 (무심볼릭, git pull 업데이트 전용)
└── minsu-desk/                 # [내 실전 작업장] setup-desk(provision_desk.py)가 생성한 독립 Git 작업장
```

| 구분 | `workshop-desk-template` (Factory Mode) | `../<name>-desk` (Active Desk Mode) |
| :--- | :--- | :--- |
| **역할** | 개인 작업장을 생성하는 **불변 템플릿 원본** (온보딩 중 변경 0건) | 매일 실무와 지식을 축적하는 **내 전용 독립 작업장** |
| **Git 저장소** | 원본 템플릿 유지 (`.env` 미생성, `setup-desk` 보존) | 새 `git init -b main` (템플릿 이력 · `origin` 0건, 미설정 시 로컬 `user.name`/`email` 자동 보완) |
| **`.claude/skills`** | `.agents/skills/`의 바이트 동일 **물리 미러** (`0` 심볼릭 링크) | **OS 네이티브 라이브 링크** (macOS 심볼릭 링크 / Windows NTFS Junction, `.gitignore` 제외 → 스킬 추가 시 수동 동기화 불필요) |
| **`CLAUDE.md`** | 일반 파일 `@AGENTS.md` (`100644`, `0` 심볼릭 링크) | **OS 네이티브 라이브 링크** (macOS 심볼릭 링크 / Windows NTFS Hardlink) + Git `HEAD` `@AGENTS.md` (`--skip-worktree`) + 4개 Git 훅 자동 복구(Auto-Heal) |
| **설계 이유** | Windows 비관리자 `.zip` 압축 해제나 `git clone` 직후 1턴에 깨진 링크 없이 바로 기동 | 실무 중 스킬·규칙서를 수정할 때 수동 동기화 없이 3대 에이전트에 즉시 반영 & 2번째 PC `git clone` 즉시 호환 |

---

## 2. Agentic Workspace 4대 영구 폴더 자산 (`P.04`)

일회성 브라우저 채팅창 대신 내 PC 작업 폴더 안에 에이전트가 상주합니다. 실행 엔진(`Claude Code` · `Antigravity` · `Codex`)은 언제든 교체할 수 있고, 아래 **4대 폴더 자산**은 `../<name>-desk` 폴더에 영구히 축적됩니다.

| # | 영구 폴더 자산 | 저장 위치 | 역할 |
| :-: | :--- | :--- | :--- |
| **01** | **작업장 규칙서 (Instructions)** | `AGENTS.md` ↔ `CLAUDE.md` | 내 업무 기준, 검증 규칙, 금지선, 역질문 원칙을 고정 (`<name>-desk`에서는 OS 네이티브 링크 + Git 훅 자동 복구) |
| **02** | **재사용 업무 매뉴얼 (Skills)** | `.agents/skills/` ↔ `.claude/skills` | 검증된 반복 절차를 모듈화한 표준 스킬 (`<name>-desk`에서는 OS 네이티브 링크로 수동 미러링 없이 즉시 공유) |
| **03** | **구조화된 내 업무 지식함 (Knowledge)** | `kb/` (`OKF v0.3`) & `archive/` | 출처 · 신뢰도 · 색인(`index.md`) · 변경 이력(`log.md`)이 `validate.py kb --strict` 검증과 함께 누적되는 장기 기억 및 Layer 2 외부 아카이브(`archive/{runs,logs}/`) |
| **04** | **도구 연결과 세이브포인트 (Tools & Safety)** | `playground/`, `imports/`, `exports/`, `scripts/`, `.claude/settings.json` | 단일 웹 도구 실험, Read-Only 원본 보관, 리포트 출고, 보안 이중 잠금(Credential Dual Lock) 및 Git 1초 복구 안전망 |

---

## 3. AI 에이전트로 하는 5가지 일 (`P.05–P.09`)

| 단계 | 실무 영역 | 작업 방식 및 검증 · 안전 기준 | 주요 폴더 |
| :-: | :--- | :--- | :--- |
| **01** | **만들기 (Build)** | 서버 설치 없이 브라우저 더블클릭으로 열리는 단일 파일(`HTML/CSS/JS`) 미니 웹 도구를 우선 제작하고, Git 세이브포인트 1초 복구 및 화면 캡처로 오류 수정 (저장 · 다중 화면이 필요한 전용 프로젝트로 확장할 때만 선택형 `build-harness` 스킬로 형제 폴더 `../<slug>` 생성) | `playground/` |
| **02** | **분석하기 (Analyze)** | `imports/` 원본은 읽기 전용(Read-Only)으로 보존하고 `uv` 스크립트(`UTF-8` + `CP949` 폴백)로 정제 · 병합 후 **`[원본 유효 행 수 == 결과 행 수]`** 및 **`[원본 합계 금액 == 결과 합계 금액 (차액 0원)]`** 100% 대조 검산 | `imports/` → `exports/` |
| **03** | **조사 · 지식화 (Research & Knowledge)** | 핵심 수치와 사실의 출처 원문(`문서명 · 쪽수 · 조항 · URL`)을 대조해 `kb/` (`OKF v0.3`, 5-섹션 `overview.md` Current-Truth Rewrite)에 축적하고, `okf-consume` · `okf-generate` · `okf-garden`과 `validate.py kb --strict` (`0 errors, 0 warnings`) 검증 후 로컬 Git 커밋 (실행 명세 · 로테이션 로그는 `archive/{runs,logs}/` 분리 보관) | `kb/`, `archive/` |
| **04** | **반복 줄이기 (Automate)** | 검증된 반복 절차를 `.agents/skills/<name>/SKILL.md`로 묶어 재사용(OS 라이브 링크로 즉시 공유); **자율 위임 경계** (`읽기 · 조회 · 초안 = 자율` / `원본 수정 · 외부 발송 · 실DB · 결제 = 사람 최종 승인`) 준수 | `.agents/skills/` |
| **05** | **분업 지휘하기 (Orchestrate)** | 모호한 요청은 **역질문(`Ask-Before-Assuming`, 최대 3문항)**으로 기준을 먼저 잠그고, `1장 기획서`와 합격 기준표(체크리스트)를 바탕으로 조사 · 작성 · 검수 역할을 분리 실행 | `kb/`, `exports/` |

---

## 4. 전 업종 6개 보편 직무 적용 지도 (`P.10`)

모든 영역을 한 번에 쓸 필요는 없습니다. 내 직무에서 가장 자주 막히는 업무에 2~3가지를 조합해 시작합니다.

| 보편 직무 영역 | 대표 반복 병목 | 주요 조합 | 내 폴더에 남는 대표 산출물 |
| :--- | :--- | :--- | :--- |
| **기획 · 전략 · PM** | 대용량 공고 · 보고서 검토, 부서별 진행 현황 취합 | 분석 + 지식화 + 분업 | 핵심 조건 비교표 · 주간 현황 점검기 · 감수 흐름 |
| **영업 · 사업개발** | 고객사 사전 조사, 조건별 견적 계산, 미팅 이력 누락 | 만들기 + 지식화 + 분업 | 단가 · 마진 시뮬레이터 · 고객사 브리핑 지식함 |
| **마케팅 · 홍보** | 경쟁사 반복 조사, 성과 시트 취합, 채널별 링크 정리 | 분석 + 지식화 + 자동화 | 실적 추이 웹 리포트 · 경쟁사 동향함 · 링크 생성기 |
| **운영 · 고객지원** | 일일 문의 · 요청 분류, 반복 안내 작성, 매뉴얼 검색 | 자동화 + 만들기 + 지식화 | 일일 문의 분류 브리프 · 회신 조립기 · 기준 정리함 |
| **재무 · 인사 · 경영지원** | 다중 거래처 정산 대조, 증빙 검토, 사내 규정 질의 | 분석 + 지식화 + 자동화 | 거래처 정산 대사표(합계 검산) · 사내 규정 정리함 |
| **연구개발 · 디자인 (심화)** | 사내 도구 요청 대기, 반복 구현, 명세 · 검증 누락 | 분업 + 만들기(확장) + 연결 | 명세 분해 · 자동 검증 게이트 · 템플릿 사내 웹 도구 |

---

## 5. 퀵스타트 (`Windows 10/11` & `macOS`)

### Step 1. 4대 코어 런타임 설치 (`git` + `uv` + `node` + `pnpm`)

**Windows 10/11 (PowerShell)**
```powershell
winget install --id Git.Git -e --source winget
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
winget install --id OpenJS.NodeJS.LTS -e --source winget
winget install --id pnpm.pnpm -e --source winget
# winget 사용이 어려운 경우: npm install -g pnpm (또는 powershell -ExecutionPolicy ByPass -c "irm https://get.pnpm.io/install.ps1 | iex")
```
> 설치 후 PowerShell 창을 한 번 닫고 다시 열어 `git --version`, `uv --version`, `node --version`, `pnpm --version`이 모두 출력되는지 확인하세요.

**macOS (Terminal)**
```bash
xcode-select --install 2>/dev/null || true
brew install git uv node pnpm
# Homebrew를 쓰지 않는 경우 uv 단독 설치:
# curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Step 2. 로컬 전용 상위 폴더에 `workshop-desk-template` 배치 (`git clone` · `Use this template` · `Download ZIP` 모두 지원)

> **[중요] OneDrive · iCloud Drive · Dropbox · Google Drive 동기화 폴더 안에 작업장을 두지 마세요.**
> 클라우드 동기화 폴더 안에 Git 저장소와 작업 파일을 두면 `.git` 파일 잠금 충돌, 실행 지연, 로컬 민감 파일의 의도치 않은 클라우드 업로드 위험이 발생합니다.

로컬 전용 상위 폴더(`C:\workspace` 또는 `~/workspace`)로 이동한 뒤 아래 명령으로 복제하거나, GitHub 저장소 페이지의 **"Use this template"** 또는 **"Download ZIP"**(압축 해제)으로 배치할 수 있습니다 (팩토리 모드는 심볼릭 링크 `0`건이며 `.git/` 폴더가 없는 `.zip` 해제 환경에서도 사전 진단과 `../<name>-desk` 생성을 그대로 지원합니다):

```bash
# Windows (PowerShell): mkdir C:\workspace -Force; cd C:\workspace
# macOS (Terminal):     mkdir -p ~/workspace && cd ~/workspace

git clone https://github.com/MaskitOfficial/workshop-desk-template.git
cd workshop-desk-template
```

권장 로컬 전용 경로:
- **Windows 10/11**: `C:\workspace\workshop-desk-template` *(이후 형제 폴더 `C:\workspace\<name>-desk` 자동 생성)*
- **macOS**: `~/workspace/workshop-desk-template` *(이후 형제 폴더 `~/workspace/<name>-desk` 자동 생성)*

### Step 3. 선호하는 에이전트에서 `setup-desk` 실행 → `../<name>-desk` 자동 생성

`workshop-desk-template` 폴더에서 에이전트를 열고 첫 인사를 건넵니다:

```bash
# Claude Code: claude
# Antigravity: agy .
# Codex:       codex --add-dir ..   # 상위 폴더(../<name>-desk) 생성을 위해 --add-dir .. 권장
```

```text
안녕! 내 데스크 셋업 시작해줘.
```

에이전트는 [`.agents/skills/setup-desk/SKILL.md`](.agents/skills/setup-desk/SKILL.md)에 따라 다음 3막을 수행합니다:
1. **Act 1**: 읽기 전용 `scripts/check_desk.py --preflight`로 4대 런타임과 상위 폴더 경로 점검 (템플릿 원본 변경 없음)
2. **Act 2**: 5문항 인터뷰 (`<name>-desk` 슬러그, 호칭, 직무 영역, 핵심 반복 업무/첫 트랙, 입력·산출물)
3. **Act 3**: `scripts/provision_desk.py`로 형제 폴더 `../<name>-desk` 생성 · OS 네이티브 링크 장착 · `OKF v0.3` 검증 · 초기 Git 커밋 완료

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

### Step 4. 세션 전환 (Session Switch) — 템플릿 창을 닫고 `../<name>-desk` 열기

> **[필수] 생성 완료 후에는 `workshop-desk-template` 세션을 닫고, 새로 생성된 `../<name>-desk` 폴더에서 새 에이전트 세션을 열어 실무를 진행하세요.**

```bash
# macOS / Linux
cd ../<name>-desk && claude   # 또는: agy ../<name>-desk / codex / code ../<name>-desk

# Windows (PowerShell)
cd ..\<name>-desk; claude     # 또는: agy ..\<name>-desk / codex / code ..\<name>-desk
```

- **GUI 전환 안내**: `VS Code / Antigravity 앱: 상단 메뉴 File → Open Folder... (파일 → 폴더 열기)에서 새 폴더 선택`
- **Codex 참고**: `workshop-desk-template`에서 초기 생성을 실행할 때는 `codex --add-dir ..`로 기동하면 `workspace-write` 샌드박스 거부 없이 형제 폴더 `../<name>-desk`를 바로 생성할 수 있으며, 세션 전환 후 새 작업장 내부에서는 일반 `codex` 명령으로 실행합니다.

---

## 6. 노트북 ↔ 사무실 PC 동기화 가이드 (Private GitHub)

생성된 `../<name>-desk`는 템플릿 `origin`이 전혀 연결되지 않은 깨끗한 독립 저장소입니다. 여러 PC에서 이어 쓰고 싶다면 본인 또는 조직 전용 **Private(비공개) GitHub 저장소**를 연결하세요.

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

- `HEAD`의 `CLAUDE.md`는 `@AGENTS.md`(`100644`)로 유지되므로 2번째 PC에 복제한 직후 `sync_desk.py --init`을 실행하기 전에도 Claude Code가 즉시 작동하며, `AGENTS.md`의 새 PC 자가 복구 규칙에 따라 에이전트가 OS 링크와 4개 Git 훅을 자동 장착합니다.
- `.git/hooks/pre-push` 훅은 실수로 `workshop-desk-template` 원본에 푸시하는 것만 차단하며, 본인 전용 Private 저장소 푸시는 정상 허용합니다.

---

## 7. 3단계 실무 확장 로드맵 (`P.11–P.13`)

### `STAGE 01 · 개인 Agentic Workspace 자립` *(현재 템플릿)*
- `../<name>-desk`에 작업장 규칙서(`AGENTS.md`), 재사용 업무 매뉴얼(`.agents/skills/`), 구조화된 지식함(`kb/`), 보안 · 검증 안전망(`scripts/`)을 세우고 5가지 실무를 자력으로 수행합니다.

### `STAGE 02 · Software Factory 정착` (`P.11`)
- 즉흥 지시(바이브 코딩)를 넘어 **역질문 인터뷰 → 명세서(Spec) · 단위 과업 분해 → 격리 구현 · 병렬 실행 → 자동 검증 게이트 · 클린룸 감수** 공정으로 결과물 품질을 안정화합니다.
- `../<name>-desk`에서는 `.claude/skills`가 OS 네이티브 링크로 연결되어 있으므로, 커뮤니티/표준 스킬을 추가하면 수동 미러링 없이 즉시 반영됩니다:
  ```bash
  npx skills@latest add mattpocock/skills
  ```

### `STAGE 03 · Multi-Workspace 지휘` (`P.12`)
- 모든 업무를 폴더 하나에 섞지 않고, **개인 본부 워크스페이스(`HQ: What & Why` — 통합 맥락 · 지식함 · 목표 명세)**에서 **전문 실행 워크스페이스(`Target Workspaces: How` — 제품/웹, 문서/교본, 데이터/운영별 고유 규칙과 로컬 검증 게이트)**를 분리 · 연결해 지휘합니다.
- 단일 파일 `playground/` 실험을 넘어 독립 형제 프로젝트(`../<slug>`)로 졸업하거나 기존 외부 폴더의 Tri-Agent 하네스를 정비할 때 선택형 [`build-harness`](.agents/skills/build-harness/SKILL.md) 스킬(`verify_harness.py`)을 사용합니다.

---

## 8. 템플릿 디렉토리 구조 및 운영 명령어

```text
workshop-desk-template/
├── README.md                                 # v1.1.0 불변 팩토리 가이드 · 퀵스타트 · 3단계 확장 로드맵
├── LICENSE                                   # Apache License 2.0 (Copyright 2026 Maskit Inc.)
├── AGENTS.md                                 # 불변 팩토리 부트스트랩 규칙서
├── CLAUDE.md                                 # Claude Code 진입 파일 (정확히 @AGENTS.md 일반 파일)
├── .gitattributes                            # UTF-8 / LF 크로스플랫폼 줄바꿈 강제
├── .gitignore                                # .env, 키 파일, 로컬 MCP 설정, imports/* 원천 제외
├── .env.example                              # 로컬 시크릿 빈칸 템플릿
├── .github/
│   └── workflows/
│       └── ci.yml                            # macOS + Windows 크로스플랫폼 클린룸 E2E 검증 CI
├── .claude/
│   ├── settings.json                         # Credential Dual Lock (.env·키 차단, .env.example 허용)
│   └── skills/                               # Factory Mode 전용 물리 미러 (무심볼릭)
├── .agents/
│   ├── mcp_config.json.example               # 선택형 MCP 설정 예시 (Antigravity/Claude 공용)
│   └── skills/                               # 재사용 업무 매뉴얼 정본 (SSoT)
│       ├── okf-consume/                      # OKF v0.3 지식 조회 · 신뢰도/신선도 스캔 (scan.py)
│       ├── okf-generate/                     # OKF v0.3 지식 생성 · 엄격 검증 (validate.py --strict)
│       ├── okf-garden/                       # OKF v0.3 건강 진단 · 역링크 · 안전 이관 (audit_okf.py, move_okf.py)
│       ├── build-harness/                    # 선택형 형제 서브 워크스페이스(../<slug>) 하네스 구축 · 검증 (verify_harness.py)
│       └── setup-desk/                       # 3-Act 불변 팩토리 오리엔테이션 + seeds/
│           ├── SKILL.md
│           └── seeds/
│               ├── AGENTS-template.md        # <name>-desk용 개인화 AGENTS.md 시드
│               └── README-desk-template.md   # <name>-desk용 개인화 README.md 시드
├── .codex/
│   └── config.toml.example                   # 선택형 Codex CLI MCP 설정 예시
├── playground/                               # Practice 01: 단일 파일 미니 웹 도구 실험 공간
├── imports/                                  # Practice 02: 외부 원본 파일 (Read-Only, Git 제외)
├── exports/                                  # 최종 공유용 리포트 · 산출물 출력 공간
├── archive/                                  # Layer 2 외부 아카이브 (runs/: 실행 명세, logs/: 로테이션 로그)
├── kb/                                       # Practice 03: OKF v0.3 지식함 골격
└── scripts/
    ├── provision_desk.py                     # v1.1.0 형제 작업장(../<slug>-desk) 독립 생성기
    ├── sync_desk.py                          # 듀얼 모드 동기화기 (Factory 미러 / Active OS 링크+Auto-Heal)
    ├── check_desk.py                         # 듀얼 모드 환경 · 링크 · 보안 · OKF v0.3 진단기 (+ --preflight)
    └── hooks/
        ├── pre-commit                        # POSIX sh 커밋 전 자동 링크 복구 · 보안 · OKF 훅
        ├── pre-push                          # POSIX sh 템플릿 원본 푸시 차단 (개인 Private 허용) 훅
        ├── post-checkout                     # POSIX sh 체크아웃 후 OS 링크·--skip-worktree 자동 유지 훅
        └── post-merge                        # POSIX sh 머지/풀 후 OS 링크·--skip-worktree 자동 유지 훅
```

### 템플릿 팩토리 점검 명령어 치트시트

```bash
# 1. Act 1 읽기 전용 사전 진단 (템플릿 원본 수정 없음)
uv run --script scripts/check_desk.py --preflight

# 2. 템플릿 유지보수 시 스킬 물리 미러 동기화 및 정합성 검증
uv run --script scripts/sync_desk.py
uv run --script scripts/sync_desk.py --check-only

# 3. 템플릿 전체 환경 · 무심볼릭 · 보안 · OKF v0.3 자가 진단
uv run --script scripts/check_desk.py

# 4. 지식함(kb/) OKF v0.3 엄격 검증 · 스캔 · 건강 감사
uv run --script .agents/skills/okf-generate/scripts/validate.py kb --strict
uv run --script .agents/skills/okf-consume/scripts/scan.py kb
uv run --script .agents/skills/okf-garden/scripts/audit_okf.py kb --strict

# 5. 워크스페이스 하네스 읽기 전용 진단
uv run --script .agents/skills/build-harness/scripts/verify_harness.py --diagnose .
```

---

## 9. 라이선스 (License)

`workshop-desk-template`은 [`Apache License 2.0`](./LICENSE) (`Copyright 2026 Maskit Inc.`) 라이선스 하에 배포됩니다.

- 본 템플릿의 소스 코드 · 스크립트 · 문서 골격은 Apache License 2.0 조건에 따라 자유롭게 사용, 수정 및 배포할 수 있습니다.
- Apache License 2.0 제6조(`Section 6. Trademarks`)에 따라, 출처 표시에 필요한 통상적이고 합리적인 범위를 넘어 `Maskit` / `마스킷` 상호, 상표, 서비스표 및 로고에 대한 사용 권한은 부여되지 않습니다(상표권 유보).
