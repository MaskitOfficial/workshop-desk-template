# Changelog (`workshop-desk-template`)

본 문서는 `workshop-desk-template`의 공식 변경 이력이자, [`.agents/skills/update-desk/SKILL.md`](.agents/skills/update-desk/SKILL.md)가 기존 개인 작업장(`../<slug>-desk`)의 미적용 개선 사항을 판별하고 안전하게 이식하기 위해 참조하는 **구조화 델타(Delta) 명세**입니다.

---

## 절대 불변 보호 목록 (Absolute Immutable Protection List — `0 B` 수정 금지)

업데이트 시 아래 경로와 자산은 어떤 버전 간 이식에서도 **단 1바이트도 수정·덮어쓰기·삭제하지 않습니다**:

- `kb/**` (사용자 지식함 문서 · 색인 · 변경 로그 일체)
- `archive/**` (실행 명세 아카이브 · 로테이션 로그 일체)
- `.env`, `.env.*` (`.env.example` 빈칸 양식만 예외)
- `imports/**` (Read-Only 원본 자료 일체)
- `exports/**` (최종 산출물 · 리포트 일체)
- `playground/**` (사용자 단일 HTML 도구 · 실험 파일 일체)
- 사용자 커스텀 스킬 (`.agents/skills/<custom>/` — 코어 4스킬 `okf-consume`, `okf-generate`, `okf-garden`, `build-harness` 외 모든 스킬)

> **팩토리 전용 미복사 자산**: `scripts/provision_desk.py`, `.agents/skills/setup-desk/`, `.agents/skills/update-desk/`, `.claude/skills/` 물리 복사본, `CHANGELOG.md`, `LICENSE`, `.github/`는 불변 템플릿 팩토리 전용이므로 기존 작업장(`../<slug>-desk`)에 복사하지 않습니다.

## 공통 이식 원칙 (Porting Principles)

- **미수정 인프라 → OS 바이트 복사 강제**: `scripts/*`, `scripts/hooks/*`, 코어 4스킬(`.agents/skills/{okf-consume,okf-generate,okf-garden,build-harness}/**`)에 사용자 커스텀 수정 흔적이 없다면 LLM 재타이핑을 절대 금지하고 OS 파일 복사(`shutil.copy2`/`cp`, UTF-8 LF 줄바꿈 + POSIX 실행권한 `0755` 보존)로 복제합니다. 사용자 커스텀 흔적이 있으면 커스텀 로직을 살려 시맨틱 병합합니다.
- **진화한 규칙서 · 설정 → 시맨틱 병합**: `AGENTS.md`, `.okf-garden.yaml`, `.gitignore`, `.env.example`, `.claude/settings.json`은 사용자의 작업장 프로필 · 커스텀 규칙 · 추가 설정을 **100% 보존**하면서 미적용 개선 항목만 병합합니다.

---

## [v1.2.0] - 2026-12-25

주요 Git 커밋: `3a1140d`, `0fa09c9`, 및 `v1.2.0` 무스크립트 원샷 자율 `update-desk` 체계 신설.

### C1. `AGENTS.md` Act First 3단 경계(`Auto`/`Suggest`/`Skip`) · 멀티턴 전환 · 기록 무게 분리 · `MEMORY.md` 이중 저장 방지 (`0fa09c9`)

- **대상 파일**:
  - 대상 작업장: `AGENTS.md`
  - 팩토리 원본/시드: `.agents/skills/setup-desk/seeds/AGENTS-template.md` (§2.3 `03 · 조사 · 지식화 (Research & Knowledge)`)
- **미적용 판별 기준**:
  - 대상 `AGENTS.md`에 아래 4가지 중 하나라도 부재할 때 미적용으로 판별:
    1. `Act First, Report Concisely` 및 `Auto` / `Suggest` / `Skip` 3단 경계 문구
    2. `멀티턴 전환 규칙` 문구
    3. `기록 무게 분리` (`kb/` 4대 정규 폴더 배치 기준) 문구
    4. `Claude Code \`MEMORY.md\` 이중 저장 방지` (`MEMORY.md` 분산 저장 금지 및 `./kb/` 일원화) 문구
- **이식 원칙**:
  - **시맨틱 병합**: 대상 `AGENTS.md`의 `## 1. 작업장 프로필 (Workspace Owner Profile)`과 사용자가 추가·수정한 모든 커스텀 규칙을 **100% 보존**하면서 §2.3 지식화 섹션에 누락된 원칙 문단만 병합합니다.
  - 시드의 `<DESK_SLUG>`, `<OWNER_NAME>` 등 플레이스홀더 토큰이 대상 `AGENTS.md`에 절대 유입되지 않게 검증합니다.
- **절대 불변 보호 목록**: `kb/**`, `archive/**`, `.env`, `.env.*`(`.env.example` 제외), `imports/**`, `exports/**`, `playground/**`, 사용자 커스텀 스킬 (`0 B`).

### C2. `scripts/check_desk.py` 2단계 `kb/log.md` 항목 길이 pre-commit 가드 (`0fa09c9`)

- **대상 파일**:
  - 대상 작업장: `scripts/check_desk.py`
  - 팩토리 원본: `scripts/check_desk.py`
- **미적용 판별 기준**:
  - 대상 `scripts/check_desk.py`에 `def check_okf_log_staged` 함수 또는 `LOG_WARN_VISIBLE_CHARS` (`120`) / `LOG_BLOCK_VISIBLE_CHARS` (`200`) 상수가 부재할 때 미적용으로 판별.
- **이식 원칙**:
  - 대상 `scripts/check_desk.py`에 사용자 커스텀 수정 흔적이 없으면 **OS 바이트 복사**(`shutil.copy2`/`cp`, LF + POSIX `0755` 보존, LLM 재타이핑 금지).
  - 사용자 커스텀 수정 흔적이 있으면 `LOG_ENTRY_RE` / `MD_LINK_URL_RE` / `BARE_URL_RE` / `LOG_WARN_VISIBLE_CHARS` / `LOG_BLOCK_VISIBLE_CHARS`, `check_okf_log_staged()`, `run_pre_commit_checks()`의 `warnings` 수집 및 `"kb/log.md" in all_staged` 호출 블록, `main()`의 warning 출력부만 시맨틱 병합합니다.
- **절대 불변 보호 목록**: `kb/**`, `archive/**`, `.env`, `.env.*`(`.env.example` 제외), `imports/**`, `exports/**`, `playground/**`, 사용자 커스텀 스킬 (`0 B`).

### C3. 코어 4스킬 PEP 723 PyYAML 의존성 범위 완화 (`pyyaml>=6.0,<7`) 및 `uv` 락파일 갱신 (`3a1140d`)

- **대상 파일**:
  - 대상 작업장: `.agents/skills/{okf-consume,okf-generate,okf-garden,build-harness}/**` (`scripts/*.py`, `scripts/*.py.lock`, `SKILL.md`, `UPSTREAM.json`, `references/compatibility-and-security.md`)
  - 팩토리 원본: `.agents/skills/{okf-consume,okf-generate,okf-garden,build-harness}/**`
- **미적용 판별 기준**:
  - 대상 코어 4스킬 스크립트(`validate.py`, `scan.py`, `audit_okf.py`, `move_okf.py`, `verify_harness.py`) 또는 `*.lock`/`SKILL.md`에 구버전 고정 핀(`pyyaml==6.0.5`)이 남아 있거나 `pyyaml>=6.0,<7`가 부재하거나, 팩토리 코어 4스킬 정본과 바이트 차이가 있을 때 미적용으로 판별.
- **이식 원칙**:
  - 미수정 코어 4스킬 파일은 **OS 바이트 복사**(`shutil.copy2`/`cp`, LF + POSIX `0755` 보존, LLM 재타이핑 절대 금지).
  - 사용자가 코어 스킬 내부를 직접 수정한 커스텀 흔적이 있으면 커스텀 로직을 살려 시맨틱 병합합니다.
  - Active Desk의 `.claude/skills`는 `.agents/skills`를 가리키는 OS 네이티브 링크이므로 `.agents/skills/`만 갱신하며 `.claude/skills`를 직접 덮어쓰지 않습니다.
- **절대 불변 보호 목록**: `kb/**`, `archive/**`, `.env`, `.env.*`(`.env.example` 제외), `imports/**`, `exports/**`, `playground/**`, 사용자 커스텀 스킬 (`0 B`).

### C4. 작업장 출처 메타데이터 `.agents/template-origin.json` 및 무스크립트 자율 `update-desk` 체계 (`v1.2.0`)

- **대상 파일**:
  - 대상 작업장: `.agents/template-origin.json` (신설 또는 갱신)
  - 팩토리 원본: `scripts/provision_desk.py` 스폰 시 자동 생성, 기존 작업장은 `.agents/skills/update-desk/SKILL.md` Step 5에서 생성·갱신 *(팩토리 전용 `.agents/skills/update-desk/`와 `CHANGELOG.md`는 대상 작업장에 미복사)*
- **미적용 판별 기준**:
  - 대상 작업장에 `.agents/template-origin.json`이 없거나, `template_version`이 `"1.2.0"` 미만이거나, 필수 키(`schema_version`, `template_id`, `template_version`, `template_commit`, `created_at`, `updated_at`) 중 하나라도 누락되었을 때 미적용으로 판별.
- **이식 원칙**:
  - `.agents/template-origin.json`이 없으면 신규 생성(`schema_version: 1`, `template_id: "workshop-desk-template"`, `template_version: "1.2.0"`, `template_commit`: 팩토리 `git rev-parse --short HEAD` 또는 `.git` 부재 시 `"zip-release"`, `created_at`/`updated_at`: 현재 UTC ISO-8601 `YYYY-MM-DDTHH:MM:SSZ`, UTF-8 LF).
  - 이미 존재하면 기존 `created_at`을 100% 보존하면서 `template_version` · `template_commit` · `updated_at`만 갱신합니다.
- **절대 불변 보호 목록**: `kb/**`, `archive/**`, `.env`, `.env.*`(`.env.example` 제외), `imports/**`, `exports/**`, `playground/**`, 사용자 커스텀 스킬 (`0 B`).

---

## [v1.1.1] - 2026-12-22

주요 Git 커밋: `fac6451` (tag `v1.1.1`).

### C1. `.okf-garden.yaml` 가드닝 설정 도입 및 `.gitignore` `.okf-backups/` 제외 추가 (`fac6451`)

- **대상 파일**:
  - 대상 작업장: `.okf-garden.yaml`, `.gitignore`
  - 팩토리 원본: `.okf-garden.yaml`, `.gitignore`
- **미적용 판별 기준**:
  - 대상 작업장에 `.okf-garden.yaml`이 부재하거나, `.gitignore`에 `.okf-backups/` 라인이 없을 때 미적용으로 판별.
- **이식 원칙**:
  - `.okf-garden.yaml`이 없으면 **OS 바이트 복사**; 이미 존재하면 사용자 정의 규칙(`mutability_rules`, `extra_id_patterns` 등)을 보존하면서 누락된 표준 키만 시맨틱 병합합니다.
  - `.gitignore`는 기존 사용자 제외 패턴 및 Active Desk 필수 항목(`.claude/skills`, `.claude/skills/`)을 유지한 채 `.okf-backups/`가 없을 때만 추가합니다.
- **절대 불변 보호 목록**: `kb/**`, `archive/**`, `.env`, `.env.*`(`.env.example` 제외), `imports/**`, `exports/**`, `playground/**`, 사용자 커스텀 스킬 (`0 B`).

### C2. Gate P1 Zero-Bias 코어 4스킬 동기화 (`fac6451`)

- **대상 파일**:
  - 대상 작업장: `.agents/skills/{okf-consume,okf-generate,okf-garden,build-harness}/**`
  - 팩토리 원본: `.agents/skills/{okf-consume,okf-generate,okf-garden,build-harness}/**`
- **미적용 판별 기준**:
  - 대상 `audit_okf.py` / `move_okf.py` / `verify_harness.py`에 `.okf-garden.yaml` 설정 로더 또는 `x-garden-mutability` 지원이 부재하거나, 팩토리 코어 4스킬 정본과 바이트 불일치가 있을 때 미적용으로 판별.
- **이식 원칙**:
  - 미수정 코어 4스킬 파일은 **OS 바이트 복사**(LF + POSIX `0755` 보존, LLM 재타이핑 금지); 사용자 커스텀 흔적이 있을 때만 시맨틱 병합합니다.
- **절대 불변 보호 목록**: `kb/**`, `archive/**`, `.env`, `.env.*`(`.env.example` 제외), `imports/**`, `exports/**`, `playground/**`, 사용자 커스텀 스킬 (`0 B`).

### C3. `AGENTS.md` 불변성 표기 키 갱신 (`x-desk-mutability` → `x-garden-mutability`) (`fac6451`)

- **대상 파일**:
  - 대상 작업장: `AGENTS.md`
  - 팩토리 원본/시드: `.agents/skills/setup-desk/seeds/AGENTS-template.md` (§2.3 `Layer 2 데스크 프로파일`)
- **미적용 판별 기준**:
  - 대상 `AGENTS.md`에 구 표기 `x-desk-mutability`만 존재하고 `x-garden-mutability` 표기가 부재할 때 미적용으로 판별 *(참고: `.okf-garden.yaml`은 하위 호환을 위해 `mutability_keys: [x-garden-mutability, x-desk-mutability]` 양쪽을 모두 인식함)*.
- **이식 원칙**:
  - **시맨틱 병합**: 사용자 프로필과 커스텀 규칙을 100% 보존하면서 해당 불변성 표기 키 안내만 `x-garden-mutability`로 갱신합니다.
- **절대 불변 보호 목록**: `kb/**`, `archive/**`, `.env`, `.env.*`(`.env.example` 제외), `imports/**`, `exports/**`, `playground/**`, 사용자 커스텀 스킬 (`0 B`).

---

## [v1.1.0] - 2026-12-22

주요 Git 커밋: `e5f555f`, `43ba75e`, `8e23e79`, `f200900`, `ad8d903`, `4581f3c` (tag `v1.1.0`, `v1.0.0` `996672f` 대비).

- **공식 OKF v0.3 3종 코어 스킬 · `build-harness` · `archive/` · `uv` 표준화 (`e5f555f`)**: 구 `explore-okf-knowledge`/`manage-okf-knowledge`를 공식 `okf-consume`, `okf-generate`, `okf-garden` 3종과 선택형 `build-harness`(`verify_harness.py`)로 전면 교체하고 Layer 2 `archive/{runs,logs}/` 골격을 도입.
- **원자적 스테이징 롤백 및 `uv` 탐색 강화 (`43ba75e`)**: 형제 폴더 스테이징 후 검증 실패 시 무잔여 롤백, 강화된 `uv` 바이너리 탐색, `check_desk.py`의 `[INFO]` 알림 필터링 추가.
- **Gate K1 비손실 큐레이션 · `--loss-check` pre-commit 차단 · 감사 R1 수정 (`8e23e79`, `f200900`)**: `Evidence` 불변 보호와 `Synthesis` 선분리 후압축(`Extract-Before-Compress`) 체계 도입, NUL 구분 pre-commit, fail-closed, 백틱 원화 금액 앵커 및 한글 파일명 증빙 보호 회귀 E2E 추가.
- **Gate S1 경량 보안 코어 및 Zero-Bias 정리 (`ad8d903`)**: `.claude/settings.json` 20개 `permissions.deny` Credential Dual Lock(`.env.example` 허용), `.gitignore`, `.env.example`, `scripts/hooks/pre-push` 원본 저장소 푸시 차단 정비.
- **입문자용 `README.md` 및 `README-desk-template.md` 전면 개편 (`4581f3c`)**: 이모지 없는 5분 시작하기 · 5가지 실무 · 6개 보편 직무 지도 · FAQ 가이드로 재작성.

> **레거시(`v1.0.0` 또는 `template-origin.json` 부재) 작업장 기준선 판별 참고**: `v1.1.0` 이전 생성 작업장을 업그레이드할 때는 위 `v1.1.1`·`v1.2.0` 항목에 더해 (1) `.claude/settings.json`에 필수 20개 `permissions.deny` 규칙 합집합 적용(`.env.*` 와일드카드 및 구 콜론 문법 제거), (2) `scripts/sync_desk.py` 및 `scripts/hooks/{pre-commit,pre-push,post-checkout,post-merge}` 4종 POSIX LF 동기화, (3) `archive/{runs,logs}/.gitkeep` 보강, (4) `.agents/skills/`에 코어 4스킬 장착을 함께 점검합니다.
