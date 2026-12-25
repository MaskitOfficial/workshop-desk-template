---
name: update-desk
description: "Factory-only one-shot autonomous upgrade runbook for existing sibling workspaces (../<slug>-desk) spawned from workshop-desk-template. Trigger on Korean or English update requests such as '업데이트', '최신 버전', '/update-desk', or 'update my desk' to auto-discover the target desk, create a pre-upgrade backup tag, compute structured CHANGELOG.md deltas, port infrastructure via OS byte copy and semantic merge while preserving kb/, archive/, .env, and user customizations 100%, pass all validators, update .agents/template-origin.json, and commit locally."
---

# Update Desk — 기존 개인 작업장 무스크립트 원샷 자율 업데이트 (Factory-Only)

이 스킬은 불변 템플릿 팩토리(`workshop-desk-template`)에서 기존에 생성해 운영 중인 형제 개인 작업장(`../<slug>-desk`)을 최신 템플릿 개선 사항으로 안전하게 업데이트하는 **팩토리 전용 무스크립트 원샷 자율 프로토콜**입니다.

---

## 핵심 실행 원칙 (One-Shot Autonomous Completion Protocol)

- **원샷 자율 완수**: 실행 도중 변경 항목마다 체크리스트 선택이나 단계별 Y/N 승인을 캐묻지 않습니다. 아래 5단계(Step 1 → Step 5)를 끝까지 자율 완수한 뒤 **3~5줄 최종 요약**(적용 항목 · 보존된 커스텀 · 검증 결과 · 1초 되돌리기 명령)만 보고합니다.
- **허용되는 사전 확인 예외는 딱 2가지뿐**:
  1. **Step 1**: 사용자가 대상 경로를 지정하지 않았고 `../` 형제 폴더에 유효한 `workshop-desk-template` 출신 작업장이 **2개 이상** 발견된 경우 (어느 작업장을 업데이트할지 **1회만** 확인).
  2. **Step 2**: 대상 작업장에 **미커밋 변경(`git status --short` 비어 있지 않음)**이 존재하는 경우 (사용자 진행 작업을 보호하기 위해 사전 세이브포인트 커밋을 남기고 진행할지 **1회만** 확인).
- **팩토리 불변성 유지**: 업데이트 과정 내내 `workshop-desk-template` 본인의 파일은 단 1바이트도 수정하지 않습니다.
- **Python 실행 단일화**: 모든 Python 명령은 반드시 `PYTHONDONTWRITEBYTECODE=1 uv run ...`으로 실행합니다.
- **원격 조작 금지**: `git push` 및 원격 저장소 변경은 절대 실행하지 않습니다.

---

## Step 1. 대상 작업장 자동 탐색 & 타입 검증

1. **자동 탐색 (`../` 형제 폴더)**:
   - 사용자가 대상 경로를 명시했다면 해당 경로를 검증 대상으로 삼습니다.
   - 경로가 미지정이면 `workshop-desk-template` 상위 폴더(`../`)의 직계 형제 폴더 중 `.agents/skills/`와 `kb/` 디렉토리를 모두 가진 폴더를 탐색합니다.
2. **타입 검증 (타 템플릿 데스크 오인 덮어쓰기 차단)**:
   - **제외 대상**: `workshop-desk-template` 본인, 내부에 `scripts/provision_desk.py`가 존재하는 다른 팩토리 사본, `.agents/skills/` 또는 `kb/`가 없는 일반 프로젝트 폴더.
   - **메타 보유 작업장**: `.agents/template-origin.json`이 있으면 `template_id == "workshop-desk-template"`인지 확인합니다. 다른 `template_id`를 가진 타 템플릿 작업장은 즉시 제외·거부합니다.
   - **레거시 작업장 (`.agents/template-origin.json` 부재)**: `scripts/sync_desk.py`, `scripts/check_desk.py`, `kb/index.md`, `AGENTS.md`가 모두 존재하고 `scripts/provision_desk.py`가 없어야 `workshop-desk-template` 출신으로 인정합니다. 이 기준을 통과하지 못하는 폴더는 절대 수정하지 않고 거부합니다.
3. **분기 처리**:
   - 유효 대상 **1개**: 확인 없이 즉시 Step 2로 진행합니다.
   - 유효 대상 **2개 이상**: 발견된 폴더 목록을 제시하고 대상 1곳을 **1회만** 확인합니다.
   - 유효 대상 **0개**: 업데이트할 작업장 경로를 **1회만** 요청합니다.
4. **상위 폴더(`../`) 쓰기 권한 차단 대응**:
   - 대상 작업장이 현재 워크스페이스(`workshop-desk-template`) 바깥에 있으므로, 샌드박스 쓰기 제한이 걸린 환경에서는 외부 경로 쓰기 권한 승격(`escalated permissions` / 승인 요청)을 요청해 진행합니다.
   - 엄격한 샌드박스 정책으로 끝내 `../` 쓰기가 차단되면 파일 일부만 수정하지 말고 즉시 중단한 뒤, 사용자에게 권한 승격 허용 또는 Codex CLI의 경우 `codex --add-dir ..`로 다시 실행하도록 안내합니다.

---

## Step 2. 자동 사전 백업 (1바이트도 수정하기 전 필수)

대상 작업장의 어떤 파일도 수정하기 전에 반드시 백업을 완료합니다:

1. **Git 상태 점검**: 대상 작업장에서 `git status --short`를 실행합니다.
2. **작업 트리가 깨끗할 때 (Clean)**:
   - 묻지 않고 즉시 로컬 경량 백업 태그를 생성합니다 (`git push` 절대 금지):
     ```bash
     git tag pre-upgrade-YYYYMMDD-HHMMSS
     ```
3. **미커밋 변경이 존재할 때 (Dirty)**:
   - 사용자의 미저장 작업을 덮어쓰지 않도록 1바이트도 수정하지 않은 상태에서 **1회만** 확인합니다:
     > "대상 작업장에 커밋되지 않은 변경 사항이 있습니다. 안전을 위해 현재 변경을 세이브포인트 커밋(`chore(upgrade): savepoint before template update`)하고 백업 태그를 남긴 뒤 업데이트를 진행할까요?"
   - 승인 시 사용자 변경분만 세이브포인트 커밋(단, `CLAUDE.md`와 `.claude/skills`는 제외) → `git tag pre-upgrade-YYYYMMDD-HHMMSS` 생성 후 진행합니다.
   - 거부 시 0바이트 수정 상태로 안전하게 중단합니다.
4. **파일 단위 보조 스냅샷 (필요 시 / Git 미초기화 환경)**:
   - Git이 없는 작업장이거나 대규모 병합 직전 안전망이 필요할 때는 수정 예정 원본 파일(`AGENTS.md`, `.okf-garden.yaml`, `.gitignore`, `.env.example`, `.claude/settings.json`, `scripts/*` 등)을 대상 작업장의 `.okf-backups/pre-upgrade-YYYYMMDD-HHMMSS/`에 복사 보관합니다(`.gitignore` 제외 영역).

---

## Step 3. 기준점 파악 & 구조화 `CHANGELOG.md` Delta 판별

1. **현재 기준점 읽기**:
   - 대상 작업장의 `.agents/template-origin.json`을 읽습니다. 파일이 없으면 레거시(`pre-1.2.0`)로 간주하고 `CHANGELOG.md`의 모든 구조화 버전 섹션을 검사합니다.
2. **구조화 `CHANGELOG.md` 전수 판별**:
   - 팩토리 루트의 [`CHANGELOG.md`](../../../CHANGELOG.md)를 읽고, 각 버전(`v1.1.1`, `v1.2.0` 등 + 레거시 기준선 참고)의 **`미적용 판별 기준`**을 대상 작업장 실제 파일에 대조해 미적용 개선 항목을 빠짐없이 추출합니다.
   - 팩토리에 `.git/`이 있고 `template_commit`이 유효한 커밋이면 `git diff <template_commit>..HEAD --stat`으로 누락된 세부 변경을 보조 확인합니다(`.git/` 없는 ZIP 배포본이면 팩토리 현재 파일과 직접 바이트·구문 대조).
3. **이미 최신인 경우**:
   - 미적용 개선 항목이 0건이고 `.agents/template-origin.json`의 `template_version`·`template_commit`도 최신이라면 불필요한 파일 수정이나 빈 커밋 없이 "이미 최신 버전입니다"라고 3줄 이내로 보고하고 종료합니다.
   - 단, 기능은 최신이지만 `.agents/template-origin.json`만 누락된 레거시 작업장이라면 Step 5로 넘어가 메타데이터 생성 · 검증 · 로컬 커밋을 마무리합니다.

---

## Step 4. 진화 존중 일괄 이식 & 자율 복구

### 4.1 절대 불변 보호 목록 (`0 B` 수정 금지)

아래 경로는 업데이트 도중 **단 1바이트도 수정·덮어쓰기·삭제하지 않습니다**:
- `kb/**`
- `archive/**`
- `.env`, `.env.*` (`.env.example` 제외)
- `imports/**`
- `exports/**`
- `playground/**`
- 사용자 커스텀 스킬 (`.agents/skills/<custom>/` — 코어 4스킬 `okf-consume`, `okf-generate`, `okf-garden`, `build-harness` 외 모든 스킬)

또한 팩토리 전용 자산(`scripts/provision_desk.py`, `.agents/skills/setup-desk/`, `.agents/skills/update-desk/`, `.claude/skills/` 물리 복사본, `CHANGELOG.md`, `LICENSE`, `.github/`)은 **절대 대상 작업장에 복사하지 않습니다**.

### 4.2 미수정 인프라 — OS 바이트 복사 강제 (LLM 재타이핑 절대 금지)

- 대상 범위: `scripts/check_desk.py`, `scripts/sync_desk.py`, `scripts/hooks/*`, 코어 4스킬(`.agents/skills/{okf-consume,okf-generate,okf-garden,build-harness}/**`).
- **바이트 복사 강제**: 미수정 인프라 파일은 절대 LLM이 내용을 다시 타이핑하거나 재생성하지 말고, 반드시 OS 파일 복사(`PYTHONDONTWRITEBYTECODE=1 uv run python -c "import os, shutil; ..."`의 `shutil.copy2` 또는 `cp`)로 복제하며 UTF-8 **LF 줄바꿈**과 POSIX 실행권한(`0755`)을 보존합니다.
- **커스텀 흔적 보존**: 대상 인프라 파일이 팩토리의 과거 어떤 정본 버전과도 다르게 사용자가 독자 로직을 추가한 흔적이 있다면 덮어쓰지 않고 사용자 커스텀 로직을 살려 시맨틱 병합합니다.
- **OS 네이티브 링크 보존**: Active Desk의 `.claude/skills`는 `.agents/skills`를 가리키는 OS 네이티브 링크(심볼릭 링크 또는 Windows NTFS Junction)입니다. `.agents/skills/`만 갱신하면 자동 반영되므로 `.claude/skills`를 직접 삭제하거나 덮어쓰지 마세요.

### 4.3 진화한 규칙서 · 설정 — 시맨틱 병합

- **`AGENTS.md`**:
  - `## 1. 작업장 프로필 (Workspace Owner Profile)`과 사용자가 추가·수정한 모든 커스텀 규칙을 **100% 보존**합니다.
  - 팩토리 시드(`.agents/skills/setup-desk/seeds/AGENTS-template.md`)에서 미적용 개선 문단만 자연스럽게 병합하고, `<DESK_SLUG>`, `<OWNER_NAME>`, `<ROLE_CATEGORY>` 등 시드 플레이스홀더 토큰이 단 1건도 남지 않았는지 확인합니다.
- **`.okf-garden.yaml`**: 없으면 바이트 복사, 있으면 사용자 정의 규칙(`mutability_rules`, `extra_id_patterns` 등)을 보존하며 누락 키만 병합합니다.
- **`.gitignore`**: 사용자 추가 규칙과 Active Desk 필수 항목(`.claude/skills`, `.claude/skills/`)을 유지한 채 팩토리 신규 제외 패턴(`.okf-backups/` 등)을 합집합 추가합니다.
- **`.env.example`**: 사용자 추가 예시 키·주석을 유지하면서 팩토리 신규 빈칸 키만 추가합니다 (실제 비밀 값 절대 기입 금지).
- **`.claude/settings.json`**: 사용자 추가 설정을 보존하면서 팩토리의 필수 20개 `permissions.deny` 규칙을 **합집합(union)** 병합합니다 (`.env.*` 와일드카드 및 구 콜론 문법 `Bash(cat:*.env*)`은 절대 넣지 않으며 존재 시 정규화합니다).

### 4.4 자율 복구 (Autonomous Self-Recovery)

- 병합 충돌, 레거시 구조 차이, `sync_desk.py` / `check_desk.py` / `validate.py` 검증 오류가 발생해도 사용자에게 넘기고 멈추지 않고, 스스로 원인을 분석해 수정하고 재검증합니다(**최대 3회 자율 수습**).
- 3회 수습 후에도 해결 불가능한 외부 환경 오류(OS 파일 잠금, 디렉토리 쓰기 권한 거부 등)인 경우에만 Step 2 백업으로 즉시 원상 복구합니다:
  - Git 백업 태그가 있으면: `git reset --hard pre-upgrade-YYYYMMDD-HHMMSS && PYTHONDONTWRITEBYTECODE=1 uv run --script scripts/sync_desk.py --heal-links`
  - 보조 스냅샷이 있으면: `.okf-backups/pre-upgrade-YYYYMMDD-HHMMSS/`에서 원본 복원
- 원복 완료 후 실패 원인 1줄과 복구 완료 사실만 간결히 안내합니다.

---

## Step 5. 기존 검증기 전수 통과 · 메타 갱신 · 안전한 로컬 커밋

대상 작업장 루트에서 아래 순서대로 완결합니다:

1. **OS 링크 복구 및 4대 검증기 전수 통과 (100% PASS 필수)**:
   ```bash
   PYTHONDONTWRITEBYTECODE=1 uv run --script scripts/sync_desk.py --heal-links
   # (scripts/hooks/*가 갱신된 경우 .git/hooks/* 동기화를 위해 --quiet-hooks 1회 추가 실행 — .env 미변경)
   PYTHONDONTWRITEBYTECODE=1 uv run --script scripts/check_desk.py
   PYTHONDONTWRITEBYTECODE=1 uv run --script .agents/skills/okf-generate/scripts/validate.py kb --strict
   PYTHONDONTWRITEBYTECODE=1 uv run --script .agents/skills/okf-garden/scripts/audit_okf.py kb --loss-check --base HEAD
   ```
   - 통과 기준: `check_desk.py` `PASS`, `validate.py kb --strict` `0 error(s), 0 warning(s)`, `audit_okf.py --loss-check` 위반 `0`건.
   - 하나라도 실패하면 Step 4.4 자율 복구 절차로 수정 후 전수 재검증합니다.

2. **`.agents/template-origin.json` 생성 또는 갱신 (UTF-8 LF)**:
   - 기존 파일이 있으면 `created_at`을 그대로 보존하고, 없으면 현재 UTC 시각(`YYYY-MM-DDTHH:MM:SSZ`)을 기록합니다.
   - `template_commit`은 팩토리 루트에서 `git rev-parse --short HEAD`로 조회하며, `.git/`이 없는 ZIP 배포본이거나 조회 실패 시 `"zip-release"`를 기록합니다.
   ```json
   {
     "schema_version": 1,
     "template_id": "workshop-desk-template",
     "template_version": "1.2.0",
     "template_commit": "<factory-short-sha-or-zip-release>",
     "created_at": "<preserved-or-now-utc-iso8601>",
     "updated_at": "<now-utc-iso8601>"
   }
   ```

3. **안전한 명시적 로컬 커밋 (`git add -A` 절대 금지!)**:
   - **`git add -A` / `git add .` 절대 금지!**
   - **`CLAUDE.md`와 `.claude/skills`는 절대 스테이징 금지!** (`HEAD:CLAUDE.md`는 `@AGENTS.md\n` + `--skip-worktree` 상태를 유지해야 하며, `.claude/skills`는 `.gitignore` 제외 OS 링크입니다.)
   - 이번 업데이트에서 실제로 수정·추가한 경로만 명시적으로 스테이징한 뒤 로컬 커밋 1건을 생성합니다:
     ```bash
     git add -- <실제-수정-추가한-경로들> .agents/template-origin.json
     git commit -m "chore(upgrade): update desk harness from workshop-desk-template <version>"
     ```
   - **`git push`는 절대 실행하지 않습니다.**

4. **최종 3~5줄 요약 보고**:
   - **적용 항목**: 업데이트된 버전(`<old> -> <new>`) 및 반영된 핵심 개선 요약
   - **보존된 커스텀**: `kb/`, `archive/`, `.env`, 개인 프로필 · 커스텀 규칙/스킬 `100%` 보존 확인
   - **검증 및 커밋**: `check_desk.py` · `validate.py kb --strict` (`0/0`) · `audit_okf.py --loss-check` 통과 + 로컬 커밋 SHA
   - **1초 되돌리기**: `cd <대상-경로> && git reset --hard pre-upgrade-YYYYMMDD-HHMMSS && PYTHONDONTWRITEBYTECODE=1 uv run --script scripts/sync_desk.py --heal-links`
