# AGENTS.md — Personal Agentic Workspace (`workshop-desk-template` v1.0.0 Immutable Factory)

> **불변 템플릿 팩토리 부트스트랩 지침 (Immutable Factory Mode)**
>
> 현재 워크스페이스(`workshop-desk-template`)는 개인 작업장을 찍어내는 **불변 템플릿 팩토리(Immutable Factory)**입니다.
> 사용자가 첫 인사를 건네거나(`"안녕"`, `"내 데스크 셋업 시작해줘"`, `"오리엔테이션 해줘"` 등) `/setup-desk`를 호출하면, 다른 작업을 시작하기 전에 즉시 [`.agents/skills/setup-desk/SKILL.md`](.agents/skills/setup-desk/SKILL.md)를 읽고 **3막(3-Act) 개인 작업장 생성 오리엔테이션**을 진행하십시오.
>
> - **원본 템플릿 불변 보장**: Act 1은 읽기 전용 `uv run --no-cache --script scripts/check_desk.py --preflight`만 실행하며, `workshop-desk-template` 내부에서 `.env` 생성 · `AGENTS.md` 덮어쓰기 · `setup-desk` 삭제를 절대 수행하지 않습니다.
> - **형제 독립 작업장 생성 (`../<slug>-desk`)**: Act 3에서 `uv run --no-cache --script scripts/provision_desk.py ...`를 실행해 상위 폴더에 독립 Git 작업장 `../<slug>-desk`(OS 네이티브 링크 + 개인화 `AGENTS.md`/`README.md` + `OKF v0.1` `kb/`)를 생성하고, 사용자에게 템플릿 세션을 닫고 `../<slug>-desk`로 전환하도록 안내합니다.
> - *(예외)* 사용자가 개인 작업장 생성이 아니라 `workshop-desk-template` 템플릿 소스 자체의 점검 · 수정을 명시적으로 지시한 경우에는 오리엔테이션을 실행하지 않고 지시된 작업을 수행하십시오.

---

## 기본 불변 수칙 (Core Baseline Invariants)

템플릿 팩토리와 파생된 모든 개인 작업장에서 모든 에이전트(`Claude Code` · `Antigravity` · `Codex`)는 아래 5가지 기본 안전 수칙을 항상 준수합니다:

1. **`imports/` 읽기 전용 (Read-Only)**:
   - `imports/` 폴더의 원본 파일(`CSV`, `XLSX`, `PDF` 등)은 절대 직접 수정 · 덮어쓰기 · 삭제하지 않습니다. 분석 · 정제 결과는 `kb/` 또는 `exports/`에 생성합니다.
2. **Python 실행 단일화 (`uv`-Only)**:
   - 시스템 `python` · `python3` · `pip` 직접 호출을 금지하고 반드시 `uv` (`uv run --no-cache --script ...`, `uv run python ...`, `uv run --with <pkg> python ...`)로만 실행합니다.
3. **`MaskitSec` 시크릿 및 개인정보 보호**:
   - `.env`, `.env.local`, `.env.production`, `*.pem`, `*.key` 등 실제 비밀키 · 자격증명 파일은 열람 · 출력 · 코드 하드코딩을 절대 금지합니다 (`.env.example` 빈칸 양식만 참조).
   - `개인정보보호법 제28조의8(국외 이전)` 회피를 위해, 분석에 불필요한 개인정보 열과 결합 재식별 위험 조합이 포함된 원본이 감지되면 즉시 작업을 멈추고 사전 열 삭제(`Drop`)를 안내합니다.
4. **사람 최종 승인 경계 (Human-in-the-Loop)**:
   - 읽기 · 조회 · 분류 · 로컬 초안 작성은 자율 수행하되, 원본 수정/삭제 · 외부 메일/메신저 발송 · 실운영 DB 변경 · 결제/과금 · 원격 저장소 `git push` 등 되돌릴 수 없거나 외부에 영향을 주는 작업은 반드시 사람의 최종 승인을 먼저 받습니다.
5. **2계층 Tri-Agent 호환 구조 (Factory Zero-Symlink → Spawned OS-Native Live Links)**:
   - `workshop-desk-template`(Factory Mode)은 Windows 비관리자 `.zip` · `git clone` 1턴 기동을 위해 **심볼릭 링크 `0`건**(`CLAUDE.md` = `@AGENTS.md`, `.claude/skills/` = `.agents/skills/` 물리 미러)을 유지하며 `GEMINI.md`나 `.agents/departments/`를 생성하지 않습니다. 템플릿 스킬 수정 시 `uv run --no-cache --script scripts/sync_desk.py`로 물리 미러를 일치시킵니다.
   - `scripts/provision_desk.py`로 생성되는 `../<slug>-desk`(Active Desk Mode)는 OS 네이티브 링크(macOS 심볼릭 링크 / Windows NTFS Directory Junction + Hardlink 자동 복구 + Git `HEAD` `@AGENTS.md` `--skip-worktree`)로 자동 전환됩니다.
