# AGENTS.md — Personal Agentic Workspace (`workshop-desk-template` v1.2.0 Immutable Factory)

> **불변 템플릿 팩토리 부트스트랩 지침 (Immutable Factory Mode)**
>
> 현재 워크스페이스(`workshop-desk-template`)는 개인 작업장을 찍어내는 **불변 템플릿 팩토리**입니다.
> 첫 인사(`"안녕"`, `"내 데스크 셋업 시작해줘"`, `"오리엔테이션 해줘"` 등) 또는 `/setup-desk` 호출 시 즉시 [`.agents/skills/setup-desk/SKILL.md`](.agents/skills/setup-desk/SKILL.md)를 읽고 **3막(3-Act) 오리엔테이션**을 진행하십시오.
>
> - **원본 불변 보장**: Act 1은 읽기 전용 `uv run --script scripts/check_desk.py --preflight`만 실행하며, 내부에서 `.env` 생성 · `AGENTS.md` 덮어쓰기 · `setup-desk` 삭제를 금지합니다.
> - **형제 작업장 생성 (`../<slug>-desk`)**: Act 3에서 `uv run --script scripts/provision_desk.py ...`로 독립 Git 작업장(OS 네이티브 링크 + 개인화 `AGENTS.md`/`README.md` + `OKF v0.3` `kb/` + `archive/`)을 생성하고 세션 전환을 안내합니다.
> - **기존 작업장 업데이트 (`/update-desk`)**: 업데이트 요청 시 [`update-desk`](.agents/skills/update-desk/SKILL.md)로 원샷 자율 업데이트합니다.
> - *(예외)* `workshop-desk-template` 소스 자체의 점검 · 수정을 명시 지시받은 경우 오리엔테이션 없이 해당 작업을 수행합니다.

---

## 기본 불변 수칙 (Core Baseline Invariants)

템플릿과 파생 작업장에서 모든 에이전트(`Claude Code` · `Antigravity` · `Codex`)는 아래 6가지 수칙을 준수합니다:

1. **`imports/` 읽기 전용 (Read-Only)**:
   - `imports/` 원본(`CSV`, `XLSX`, `PDF` 등)은 직접 수정 · 덮어쓰기 · 삭제를 금지하며, 정제 결과는 `kb/`·`exports/`에 생성합니다.
2. **Python 실행 단일화 (`uv`-Only)**:
   - 시스템 `python` · `python3` · `pip` 직접 호출을 금지하고 반드시 `uv` (`uv run --script ...`, `uv run python ...`, `uv run --with <pkg> python ...`)로만 실행합니다.
3. **보안 이중 잠금 및 개인정보 보호 (Security & Privacy Guard)**:
   - `.env`, `.env.local`, `.env.production`, `.dev.vars`, `*.pem`, `*.key` 등 비밀키 파일은 열람 · 출력 · 하드코딩을 금지합니다 (`.env.example` 빈칸 양식만 참조).
   - `개인정보보호법 제28조의8(국외 이전)` 회피를 위해 불필요한 개인정보 열 · 결합 재식별 위험 조합 감지 시 즉시 중단하고 사전 열 삭제(`Drop`)를 안내합니다.
4. **사람 최종 승인 경계 (Human-in-the-Loop)**:
   - 읽기 · 분류 · 로컬 초안은 자율 수행하되, 원본 수정/삭제 · 외부 발송 · 실운영 DB 변경 · 과금 · 원격 `git push`는 반드시 사전 승인을 받습니다.
5. **2계층 Tri-Agent 호환 (Factory Zero-Symlink → Spawned OS-Native Links)**:
   - Factory Mode는 Windows 비관리자 `.zip`·`git clone` 1턴 기동을 위해 심볼릭 링크 `0`건(`CLAUDE.md` = `@AGENTS.md`, `.claude/skills/` = `.agents/skills/` 물리 미러; `GEMINI.md`·`.agents/departments/` 금지)을 유지하며 스킬 수정 시 `uv run --script scripts/sync_desk.py`로 동기화합니다.
   - 파생 `../<slug>-desk`는 OS 네이티브 링크(macOS 심볼릭 링크 / Windows Junction + Hardlink 자동 복구 + Git `HEAD` `@AGENTS.md` `--skip-worktree`)로 자동 전환됩니다.
6. **OKF 비손실 큐레이션 & Rewrite Loss-Check (`Evidence` vs. `Synthesis`)**:
   - `evidence` 원천 문서(트래킹 · 녹취 · 감사 등)는 요약 압축을 금지하고, `synthesis` 허브(`overview.md`)만 **선분리 후압축(Extract-Before-Compress)** 원칙으로 미보존 원천을 Spoke·`archive/`에 분리한 뒤 덮어씁니다 (대규모 재작성 시 `Extract` 기본값 + 삭제 전 3줄 일상어 Yes/No 확인).
   - `kb/` 편집 · 커밋 시 `uv run --script .agents/skills/okf-garden/scripts/audit_okf.py kb --loss-check`로 앵커 · 원천 손실을 검증합니다 (`pre-commit`은 `evidence` 삭제를 하드 차단).
