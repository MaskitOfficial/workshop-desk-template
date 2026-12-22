---
name: setup-desk
description: "1-Time 3-Act Interactive Orientation for Personal Agentic Workspace (workshop-desk-template v1.1.0 Immutable Factory). Activate on the user's first greeting or setup request to run read-only preflight checks (Act 1), interview the user's desk slug, role, and primary workflows (Act 2), and spawn a brand-new sibling workspace ../<slug>-desk via scripts/provision_desk.py with OS-native links while leaving workshop-desk-template 100% untouched (Act 3)."
---

# Setup Desk (`v1.1.0`) — 불변 템플릿 팩토리 3막(3-Act) 개인 작업장 생성 오리엔테이션

이 스킬은 불변 템플릿 팩토리(`workshop-desk-template`)에서 **읽기 전용 환경 사전 진단(Act 1) → 5문항 직무 · 업무 인터뷰(Act 2) → 형제 폴더 `../<slug>-desk` 독립 작업장 자동 생성 및 세션 전환 안내(Act 3)**를 한 번에 진행하는 오리엔테이션 런북입니다.

---

## 진행 원칙 (Immutable Factory Rules)

- **원본 템플릿 불변성 (`Zero Mutation`)**: `workshop-desk-template` 내부에서 `.env` 생성, `AGENTS.md` 덮어쓰기, `setup-desk` 삭제, `sync_desk.py --init` 실행을 **절대 수행하지 않습니다.** 템플릿 폴더는 언제나 깨끗한 원본 상태로 유지됩니다.
- **형제 독립 작업장 생성 (`../<slug>-desk`)**: 실제 개인 작업장은 상위 폴더에 새 폴더 `../<slug>-desk`(예: `../minsu-desk`)로 생성되며, 독립 `git init -b main`과 OS 네이티브 링크(macOS 심볼릭 링크 / Windows NTFS Junction + Hardlink 자동 복구)가 장착됩니다.
- **간결하고 친절한 진행**: `uv`와 크로스플랫폼 스크립트만 사용하며, 에이전트가 직접 수행할 수 있는 진단과 생성을 처리한 뒤 꼭 필요한 답변만 한 번에 묻습니다.

---

## Act 1. 읽기 전용 환경 · 팩토리 사전 진단 (Read-Only Pre-Flight)

사용자가 첫 인사를 건네거나 셋업을 요청하면 **먼저 아래 읽기 전용 명령 1개만 실행**합니다 (`workshop-desk-template` 파일을 수정하지 않음):

```bash
uv run --script scripts/check_desk.py --preflight
```

### 사전 진단 결과별 안내

1. **4대 코어 런타임(`git`, `uv`, `node`, `pnpm`) 누락 시**:
   - `check_desk.py --preflight`가 출력한 OS별 설치 명령을 안내하고 설치 완료 후 다시 확인합니다.
   - **Windows 10/11 (PowerShell)**:
     - `git`: `winget install --id Git.Git -e --source winget`
     - `uv`: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
     - `node`: `winget install --id OpenJS.NodeJS.LTS -e --source winget`
     - `pnpm`: `winget install --id pnpm.pnpm -e --source winget` (또는 `npm install -g pnpm`, `powershell -ExecutionPolicy ByPass -c "irm https://get.pnpm.io/install.ps1 | iex"`)
   - **macOS (Terminal)**:
     - `brew install git uv node pnpm`
2. **상위 생성 경로 클라우드 동기화 경고 (`OneDrive`, `iCloud`, `Dropbox`, `Google Drive`) 발생 시**:
   - 형제 폴더 `../<slug>-desk`가 클라우드 동기화 폴더 내부에 놓이면 `.git` 잠금 충돌 및 로컬 민감 파일의 의도치 않은 업로드 위험이 있음을 알리고, 로컬 전용 경로(`Windows: C:\workspace\`, `macOS: ~/workspace/`)로 이동하거나 `--parent-dir`로 로컬 경로를 지정하도록 권장합니다.
3. **진단 통과 시**:
   - `workshop-desk-template` 원본은 그대로 보존되고 상위 폴더에 나만의 독립 작업장(`../<slug>-desk`)이 새로 생성됨을 짧게 안내한 뒤 바로 Act 2 질문 5개를 제시합니다.

---

## Act 2. 5문항 역할 · 업무 인터뷰 (한 턴에 묻고 대기)

사용자에게 아래 5가지를 한 번에 간결하게 물어보고 답변을 기다립니다:

1. **새 작업장 폴더 이름 (`<slug>-desk`)**: 상위 폴더(`../`)에 만들 영문 소문자 작업장 이름 (예: `minsu-desk`, `pm-desk`; `minsu`만 입력해도 자동으로 `minsu-desk`로 생성)
2. **호칭 / 이름**: 작업장 규칙서(`AGENTS.md`)와 `README.md`에 기록할 이름 또는 닉네임 (예: `김민수`)
3. **직무 영역** (아래 6개 보편 직무 중 선택하거나 자유롭게 답변):
   - `기획 · 전략 · PM`
   - `영업 · 사업개발`
   - `마케팅 · 홍보`
   - `운영 · 고객지원`
   - `재무 · 인사 · 경영지원`
   - `연구개발 · 디자인 (심화)`
4. **핵심 반복 업무 및 첫 주력 트랙**: 가장 먼저 정리하고 싶은 정기 업무 · 프로젝트 (예: 월간 거래처 정산 대사, 제안서 공고 비교 및 리서치, 주간 현황 취합)
5. **주로 다루는 입력 자료와 선호 산출물 형태**: 예) 엑셀/CSV 원본 → 합계 검산 대사표 + 시각화 웹 리포트, PDF 공고 → 핵심 조건 비교표, 미니 웹 계산기 등

*(여기서 턴을 마치고 사용자의 답변을 기다립니다.)*

---

## Act 3. `../<slug>-desk` 독립 작업장 생성 및 세션 전환 안내

사용자가 답변하면:

1. **트랙 메타데이터 도출 및 `scripts/provision_desk.py` 실행**:
   - 사용자의 4번 답변에서 영문 소문자 하이픈 슬러그(`--track-slug`, 예: `monthly-settlement`), 읽기 쉬운 제목(`--track-title`), 간결한 한 줄 요약(`--track-summary`)을 도출합니다.
   - **샌드박스 외부 경로 승인 안내 (`../<slug>-desk`)**: 생성 경로 `../<slug>-desk`는 현재 `workshop-desk-template` 폴더 바깥(상위 형제 경로)에 위치합니다. 샌드박스가 적용된 에이전트(`Codex CLI` `workspace-write` / `Claude Code` / `Antigravity`)에서는 `scripts/provision_desk.py` 실행 시 **워크스페이스 외부 쓰기 / 권한 승격 승인(`escalated permissions` / 승인 요청)**을 요청해 실행하십시오. 만약 엄격한 샌드박스 정책으로 `../` 쓰기가 끝내 차단된다면, 임의로 현재 템플릿 폴더 내부에 생성하지 말고 사용자에게 터미널에서 직접 실행할 아래 **1줄 명령어**를 그대로 출력해 안내하거나 Codex를 `codex --add-dir ..`로 다시 실행하도록 안내합니다.
   - 아래 명령을 실행해 형제 폴더 `../<slug>-desk`를 생성 · 초기화 · OKF 검증 · 전체 건강 진단까지 한 번에 완료합니다 (상위 경로가 클라우드 폴더여서 사용자가 별도 로컬 경로를 지정한 경우 `--parent-dir "<로컬-상위-경로>"` 추가):
     ```bash
     uv run --script scripts/provision_desk.py \
       --slug "<slug>-desk" \
       --owner "<호칭/이름>" \
       --role "<직무 영역>" \
       --workflows "<핵심 반복 업무>" \
       --outputs "<입력 자료 및 선호 산출물>" \
       --track-slug "<영문-트랙-슬러그>" \
       --track-title "<첫 트랙 제목>" \
       --track-summary "<첫 트랙 한 줄 요약>"
     ```
2. **템플릿 팩토리 무변경 확인 (`.git` 없는 GitHub `Download ZIP` 압축 해제 환경 포함)**:
   - 아래 크로스플랫폼 명령으로 `workshop-desk-template`의 작업 트리가 100% 깨끗한지 확인합니다 (`.git/`이 없는 `.zip` 압축 해제 환경에서도 오류 없이 통과):
     ```bash
     uv run python -c "import pathlib, subprocess; print(subprocess.check_output(['git', 'status', '--short'], text=True).strip() or 'CLEAN (git)' if pathlib.Path('.git').exists() else 'CLEAN (zip-extract, no .git)')"
     ```
3. **세션 전환 가이드 (Session Switch Handoff Guide) 제시**:
   - 생성 완료된 새 작업장 경로(`../<slug>-desk`)와 내부에 자동 구성된 핵심 자산(`AGENTS.md`, `README.md`, OS 네이티브 링크 `CLAUDE.md` & `.claude/skills`, 로컬 `.env`, `OKF v0.3` 3종 코어 스킬 `okf-consume`/`okf-generate`/`okf-garden` + 선택형 `build-harness`, `kb/tracking/YYYY-MM-DD-work-tracking.md`, `kb/tracks/<track-slug>/overview.md`, `archive/{runs,logs}/`, 독립 Git `main` 커밋)을 안내합니다. (참고: `build-harness`는 추후 `playground/` 단일 파일 실험을 넘어 전용 형제 프로젝트 `../<slug>`로 졸업할 때 선택적으로 쓰는 스킬입니다.)
   - **현재 `workshop-desk-template` 세션을 닫고, 새 작업장 `../<slug>-desk`에서 새 에이전트 세션을 열어 시작**하도록 CLI 명령과 GUI 전환 안내를 함께 명확히 제시합니다:
     - **Claude Code**: `cd ../<slug>-desk && claude` *(Windows PowerShell: `cd ..\<slug>-desk; claude`)*
     - **Antigravity**: `agy ../<slug>-desk`
     - **Codex**: `cd ../<slug>-desk && codex`
     - **VS Code**: `code ../<slug>-desk`
     - **GUI 전환 안내**: `VS Code / Antigravity 앱: 상단 메뉴 File → Open Folder... (파일 → 폴더 열기)에서 새 폴더 선택`
   - 새 작업장을 연 직후 바로 붙여넣어 써볼 수 있는 **직무 · 트랙 맞춤형 첫 실습 프롬프트 3가지**를 제안합니다 (예: `playground/` 단일 파일 미니 웹 도구 제작, `imports/` 원본 검산 분석, `kb/` 출처 기반 리서치 정리).
   - **노트북 ↔ 사무실 PC Private GitHub 동기화 안내**: 원할 경우 새 작업장(`../<slug>-desk`) 안에서 본인 전용 **Private(비공개)** GitHub 저장소를 연결해 동기화할 수 있음을 안내합니다:
     ```bash
     git remote add origin https://github.com/<내-계정>/<slug>-desk.git
     git push -u origin main
     ```
