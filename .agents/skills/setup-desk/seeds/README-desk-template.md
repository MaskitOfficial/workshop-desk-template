# `<DESK_SLUG>` — <OWNER_NAME>의 개인 Agentic Workspace

**특정 AI 도구나 모델이 바뀌어도 내 PC 폴더에 자산이 남는 개인 Agentic Workspace (`STAGE 01`)**

> 공개 실무 교본 『AI에게 일 맡기는 법』 (5부 16챕터 오픈 실무 웹 핸드북): **https://ax.maskit.co.kr/handbook/**

---

## 1. 작업장 프로필 (Workspace Owner Profile)

| 항목 | 설정 값 |
| :--- | :--- |
| **작업장 식별자 (Workspace)** | `<DESK_SLUG>` |
| **사용자 (Owner)** | <OWNER_NAME> |
| **직무 영역 (Role)** | <ROLE_CATEGORY> |
| **핵심 반복 업무 · 주력 트랙** | <PRIMARY_WORKFLOWS> |
| **주력 입력 자료 · 선호 산출물** | <TOOLS_AND_OUTPUTS> |

---

## 2. 첫날 바로 따라 해보는 실전 요청 5선

1. **만들기 (`playground/` 단일 HTML 도구)**: "단가·수량·할인율을 입력하면 총액과 마진율을 계산하고 표로 복사할 수 있는 단일 HTML 도구를 `playground/`에 만들고 로컬 Git에 커밋해 줘."
2. **분석하기 (`imports/` 합계 검산 분석)**: "`imports/`에 넣은 CSV/엑셀 원본은 수정하지 말고 `uv` 스크립트로 집계해, 원본 유효 행 수와 합계 금액 차액이 0원인지 검산한 뒤 `exports/`에 리포트를 저장해 줘."
3. **조사 · 지식화 (`kb/` 출처 기반 축적)**: "`imports/` 문서의 핵심 조건과 예외 조항을 출처(문서명·쪽수·조항)와 함께 `kb/references/`에 저장하고 `validate.py kb --strict` 통과 후 커밋해 줘."
4. **반복 줄이기 (절차 스킬화)**: "방금 검증한 정기 정리 절차를 `.agents/skills/` 아래 재사용 스킬(`SKILL.md`)로 만들고, 원본 수정·외부 발송 전 사람 승인 규칙을 넣어 줘."
5. **분업 지휘하기 (역질문 기획서)**: "새 기획서를 바로 쓰지 말고 빠진 기준을 최대 3개 역질문으로 먼저 확인한 뒤, 1장 기획서와 합격 기준표를 세워 조사·작성·검수 순서대로 진행해 줘."

> **[선택형 외부 도구(MCP) 팁]** 처음에는 MCP 0개로 가볍게 시작하고, Notion · Slack · Brave Search 연결이 필요할 때만 로컬 `.env`에 토큰을 직접 입력한 뒤 `uv run --script scripts/sync_desk.py`를 실행하세요. Claude Code 사용자는 별도 토큰 발급 대신 `claude mcp add`로 원격 MCP 서버에 OAuth 로그인 연결할 수도 있습니다.

---

## 3. 4대 영구 폴더 자산

| # | 영구 폴더 자산 | 저장 위치 | 역할 |
| :-: | :--- | :--- | :--- |
| **01** | **작업장 규칙서 (Instructions)** | `AGENTS.md` ↔ `CLAUDE.md` | 내 업무 기준, 검증 규칙, 금지선, 역질문 원칙을 고정 (`CLAUDE.md`는 OS 네이티브 링크로 실시간 결합) |
| **02** | **재사용 업무 매뉴얼 (Skills)** | `.agents/skills/` ↔ `.claude/skills` | 검증된 반복 절차를 모듈화한 표준 스킬 (OS 네이티브 라이브 링크로 3대 에이전트 즉시 공유) |
| **03** | **구조화된 내 업무 지식함 (Knowledge)** | `kb/` (`OKF v0.3`) & `archive/` | 출처 · 신뢰도 · 색인(`index.md`) · 변경 이력(`log.md`)이 `validate.py kb --strict` 검증과 함께 누적되는 장기 기억 및 Layer 2 외부 아카이브(`archive/{runs,logs}/`) |
| **04** | **도구 연결과 세이브포인트 (Tools & Safety)** | `playground/`, `imports/`, `exports/`, `archive/`, `scripts/`, `.claude/settings.json` | 단일 웹 도구 실험, Read-Only 원본 보관, 리포트 출고, 실행 명세 아카이브, 보안 이중 잠금(Credential Dual Lock) 및 Git 1초 복구 안전망 |

---

## 4. 5가지 핵심 실무 요약

1. **`01 · 만들기 (Build)`**: `playground/`에 서버 설치 없이 브라우저로 열리는 단일 파일(`HTML/CSS/JS`) 미니 웹 도구를 우선 제작하고, Git 세이브포인트 1초 복구와 화면 캡처로 디버깅합니다 (다중 화면 · 영속 저장이 필요한 전용 프로젝트로 확장할 때만 선택형 `build-harness` 스킬로 형제 폴더 `../<slug>` 개설).
2. **`02 · 분석하기 (Analyze)`**: `imports/` 원본은 읽기 전용(Read-Only)으로 보존하고 `uv` 스크립트(`UTF-8` + `CP949` 폴백)로 처리한 뒤 **`[원본 유효 행 수 == 결과 행 수]`** 및 **`[원본 합계 금액 == 결과 합계 금액 (차액 0원)]`** 100% 대조 검산 후 `exports/`에 출고합니다.
3. **`03 · 조사 · 지식화 (Research & Knowledge)`**: 핵심 수치와 사실의 출처 원문(`문서명 · 쪽수 · 조항 · URL`)을 대조해 `kb/`(`OKF v0.3`, `evidence` 불변 원천 보호 · `synthesis` 5-섹션 `overview.md` 선분리 후압축)에 축적하고, `okf-consume` · `okf-generate` · `okf-garden`과 `validate.py kb --strict` (`0 errors, 0 warnings`) 통과 후 로컬 Git에 커밋합니다 (일회성 실행 명세 · 로테이션 로그는 `archive/{runs,logs}/` 분리 보관).
4. **`04 · 반복 줄이기 (Automate)`**: 2회 이상 검증된 반복 절차는 `.agents/skills/<name>/SKILL.md`로 묶어 재사용하고, 자율 위임 경계(`읽기·조회·초안 = 자율` / `원본 수정·외부 발송·실DB·결제·git push = 사람 최종 승인`)를 준수합니다.
5. **`05 · 분업 지휘하기 (Orchestrate)`**: 모호한 요청은 역질문(`Ask-Before-Assuming`, 최대 3문항)으로 기준을 잠근 뒤 `1장 기획서`와 합격 기준표(체크리스트)로 조사 · 작성 · 검수 역할을 분리 실행합니다.

---

## 5. OS 네이티브 라이브 링크 구조 (Zero Manual Sync)

`<DESK_SLUG>`은 `Claude Code` · `Antigravity` · `Codex` 3대 에이전트가 별도 수동 동기화 없이 동일한 규칙서와 스킬을 읽도록 운영체제에 맞는 네이티브 링크를 자동 구성합니다.

- **`.claude/skills` → `.agents/skills`**:
  - **macOS / Linux / Windows(개발자 모드 ON)**: 디렉토리 심볼릭 링크 (`../.agents/skills`)
  - **Windows 10/11(일반 권한, 개발자 모드 OFF)**: **NTFS Directory Junction**
  - `.claude/skills`는 `.gitignore`에 제외되어 있어 Git 오염이 없으며, `.agents/skills/`에 새 스킬을 추가하거나 수정하면 **수동 동기화 명령 없이 3대 에이전트에 즉시 반영**됩니다.
- **`CLAUDE.md` ↔ `AGENTS.md`**:
  - **macOS / Linux / Windows(개발자 모드 ON)**: 파일 심볼릭 링크 (`CLAUDE.md -> AGENTS.md`)
  - **Windows 10/11(일반 권한)**: **NTFS Hardlink**
  - Git `HEAD`에는 크로스플랫폼 복제 안전성을 위해 `CLAUDE.md`가 `@AGENTS.md`(`100644`)로 1회 커밋되고 `--skip-worktree`가 적용됩니다.
  - 편집기 저장으로 하드링크가 분리되거나 `git reset --hard`로 롤백되더라도 `pre-commit` · `post-checkout` · `post-merge` 훅의 자동 복구(Auto-Heal)가 직전 동기화 해시(`.git/desk-agents-hash`)와 `HEAD:AGENTS.md`를 기준으로 변경을 정본 `AGENTS.md`에 안전하게 반영하고 링크를 재결합합니다(양쪽 충돌 시 덮어쓰지 않고 중단).

---

## 6. 2번째 PC (노트북 ↔ 사무실 PC) Private GitHub 동기화 가이드

1. **현재 PC에서 개인/조직 전용 Private(비공개) GitHub 저장소 연결** *(Public 저장소 금지)*:
   ```bash
   git remote add origin https://github.com/<내-계정>/<DESK_SLUG>.git
   git push -u origin main
   ```
   > `.env`, 비밀키(`*.pem`, `*.key`), 로컬 MCP 설정, `imports/` 원본 자료, `.claude/skills` OS 링크는 `.gitignore`와 `pre-commit` 시크릿 스캐너로 차단되므로 원격 저장소에 올라가지 않습니다.
2. **2번째 PC에서 로컬 전용 경로에 복제 및 1회 초기화** *(OneDrive · iCloud · Dropbox · Google Drive 동기화 폴더 밖 권장)*:
   ```bash
   # Windows: C:\workspace\<DESK_SLUG> / macOS: ~/workspace/<DESK_SLUG>
   git clone https://github.com/<내-계정>/<DESK_SLUG>.git
   cd <DESK_SLUG>
   uv run --script scripts/sync_desk.py --init
   uv run --script scripts/check_desk.py
   ```
   > Git `HEAD`의 `CLAUDE.md`가 `@AGENTS.md`이므로 복제 직후 에이전트를 먼저 열어도 `AGENTS.md`의 새 PC 자가 복구 규칙에 따라 `scripts/sync_desk.py --init`이 자동 실행됩니다.

---

## 7. 실무 확장 로드맵 (`STAGE 02` & `STAGE 03`)

- **`STAGE 02 · Software Factory 정착`**:
  - 역질문 인터뷰 → 명세서(Spec) · 단위 과업 분해 → 격리 구현 · 병렬 실행 → 자동 검증 게이트 · 클린룸 감수 공정으로 품질을 안정화합니다.
  - 검증된 커뮤니티/표준 스킬을 온디맨드로 추가하면 OS 네이티브 라이브 링크 덕분에 `.claude/skills`까지 즉시 반영됩니다:
    ```bash
    npx skills@latest add mattpocock/skills
    ```
- **`STAGE 03 · Multi-Workspace 지휘`**:
  - 본 개인 작업장을 **본부 워크스페이스(`HQ: What & Why` — 통합 맥락 · 지식함 · 목표 명세)**로 두고, 제품/웹 · 문서 · 데이터별 **전문 실행 워크스페이스(`Target Workspaces: How`)**를 분리 · 지휘하여 검증 통과 산출물과 이력만 본부 `kb/`로 회수합니다.
  - 전용 형제 프로젝트(`../<slug>`)를 새로 열거나 기존 외부 폴더의 Tri-Agent 하네스를 정비할 때 선택형 [`build-harness`](.agents/skills/build-harness/SKILL.md) 스킬(`verify_harness.py`)을 사용합니다.

---

## 8. 상시 운영 명령어 치트시트

```bash
# 1. 작업장 전체 환경 · OS 링크 · 보안 · OKF v0.3 자가 진단
uv run --script scripts/check_desk.py

# 2. OS 네이티브 링크 / 훅 복구 또는 .env 변경 후 선택형 MCP 동기화
uv run --script scripts/sync_desk.py

# 3. 지식함(kb/) OKF v0.3 엄격 검증 · 건강 감사 · 손실 검증
uv run --script .agents/skills/okf-generate/scripts/validate.py kb --strict
uv run --script .agents/skills/okf-garden/scripts/audit_okf.py kb --strict
uv run --script .agents/skills/okf-garden/scripts/audit_okf.py kb --loss-check --base HEAD

# 4. 지식함(kb/) 개념 스캔 및 키워드 검색
uv run --script .agents/skills/okf-consume/scripts/scan.py kb
uv run --script .agents/skills/okf-consume/scripts/scan.py kb --grep "<검색어>"

# 5. (선택) 형제 프로젝트(../<slug>) 하네스 읽기 전용 진단
uv run --script .agents/skills/build-harness/scripts/verify_harness.py --diagnose "../<slug>"
```
