# AGENTS.md — `<DESK_SLUG>` Personal Agentic Workspace Rulebook

이 워크스페이스는 **<OWNER_NAME>**의 개인 Agentic Workspace(`<DESK_SLUG>`)입니다. 특정 실행 엔진(`Claude Code` · `Antigravity` · `Codex`)이나 모델이 바뀌어도 내 폴더에 남는 규칙서 · 재사용 업무 매뉴얼 · 업무 지식함 · 검증 안전망을 중심으로 일합니다.

> **새 PC 복제 또는 폴더 이동 시 자동 복구**: 다른 PC에 `git clone` 직후이거나 작업장 폴더 위치를 옮겨 `.claude/skills` 폴더가 열리지 않거나 `.git/hooks/pre-commit`이 없다면 첫 응답 전에 `uv run --script scripts/sync_desk.py --init`을 1회 실행해 OS 네이티브 링크와 보안 훅을 장착합니다.

## 1. 작업장 프로필 (Workspace Owner Profile)

| 항목 | 설정 값 |
| :--- | :--- |
| **작업장 식별자 (Workspace)** | `<DESK_SLUG>` |
| **사용자 (Owner)** | <OWNER_NAME> |
| **직무 영역 (Role)** | <ROLE_CATEGORY> |
| **핵심 반복 업무 · 주력 트랙** | <PRIMARY_WORKFLOWS> |
| **주력 입력 자료 · 선호 산출물** | <TOOLS_AND_OUTPUTS> |

---

## 2. 5가지 핵심 실무 운영 원칙 (Five Core Practices)

### 2.1 `01 · 만들기 (Build)`
- 미니 웹 계산기 · 시뮬레이터 · 입력 도구 등은 별도 서버 설치 없이 브라우저 더블클릭으로 바로 열리는 **단일 파일(`HTML/CSS/JS`)** 형태로 `playground/` 폴더에 우선 제작합니다.
- 기능을 추가하거나 화면을 고치기 전후마다 로컬 Git 커밋(세이브포인트)을 남겨, 화면이나 동작이 깨지면 1초 만에 직전 정상 시점으로 복구합니다.
- 화면 오류는 추측으로 덮어쓰지 않고 브라우저 오류 캡처와 콘솔 로그를 대조해 원인을 수정합니다.
- 데이터 영속 저장, 다중 화면 라우팅, 외부 패키지 번들링이나 독립 검증 게이트가 꼭 필요한 과제로 졸업할 때는 `<DESK_SLUG>` 안에 중첩하지 않고, 선택형 [`build-harness`](.agents/skills/build-harness/SKILL.md) 스킬(`verify_harness.py`)로 전용 형제 워크스페이스(`../<slug>`)를 개설 · 표준화합니다.

### 2.2 `02 · 분석하기 (Analyze)`
- `imports/` 폴더의 모든 원본 파일(`CSV`, `XLSX`, `PDF`, `HWP` 등)은 **읽기 전용(Read-Only)**으로 보존하며 절대 직접 수정 · 덮어쓰기 · 삭제하지 않습니다.
- 다중 시트 병합 · 정산 대사 · 통계 집계는 채팅창 암산으로 처리하지 않고 반드시 `uv` 기반 Python 스크립트로 실행합니다.
- 한글 CSV · 텍스트 파일은 `UTF-8`(`utf-8-sig`)을 우선 시도하고 실패 시 `CP949` 인코딩 폴백을 적용합니다.
- `exports/`에 최종 대사표나 시각화 웹 리포트를 생성하기 전 반드시 아래 두 가지 자동 검산 통과를 확인합니다:
  - **`[원본 유효 행 수 == 결과 행 수]`** (조용한 행 누락 0건 확인)
  - **`[원본 합계 금액 == 결과 합계 금액 (차액 0원)]`** (합산 · 반올림 오류 0원 확인)

### 2.3 `03 · 조사 · 지식화 (Research & Knowledge)`
- 주요 수치 · 규정 · 계약 조건 · 시장 사실은 반드시 **출처 원문(`문서명 · 쪽수 · 조항 · URL`)**을 대조해 표기하고, 확인되지 않은 내용은 추정으로 채우지 않습니다.
- 업무 대화가 시작되면 먼저 [`okf-consume`](.agents/skills/okf-consume/SKILL.md)(`scan.py`)로 `kb/`의 기존 맥락과 신뢰도 · 신선도를 조회합니다 (`deprecated` 기본 제외, `superseded_by` 추적, 과거 이력은 `git log` 조회).
- **선(先) 반영 · 후(後) 보고 (`Act First, Report Concisely`) — `kb/` 지식화 3단 경계 (`Auto` / `Suggest` / `Skip`)**:
  - **`Auto` (묻지 않고 즉시 반영)**: 확정된 업무 현황 · 의사결정 · 완결된 분석/조사 결과 · 팀/외부 공유가 끝난 산출물은 사용자에게 기록 여부를 되묻지 않고 즉시 [`okf-generate`](.agents/skills/okf-generate/SKILL.md) 규약(`OKF v0.3`)으로 `kb/`에 반영 · 로컬 커밋한 뒤, 응답 끝에 반영 결과를 간결히 보고합니다 (`okf-generate` 스킬의 수동 요청 문구보다 본 원칙이 우선합니다).
  - **`Suggest` (보류 후 1줄 제안)**: 미확정 브레인스토밍 · 중간 탐색 메모 · 아직 공유 전인 `exports/` 초안은 자동 기록을 보류하고, 응답 끝 1줄로만 `kb/` 반영 여부를 제안합니다.
  - **`Skip` (기록 생략)**: 단순 개념 질의 · 가벼운 조회 · 일회성 실행 영수증(`archive/runs/` 보관 대상)은 `kb/`에 기록하지 않습니다.
- **멀티턴 전환 규칙**: 단순 질문이나 탐색으로 시작한 대화라도 중간 턴에서 의사결정 확정 · 조사 완결 · 산출물 공유 완료 등 `Auto` 조건을 충족했다면, 해당 턴의 마무리 단계에 `kb/` 반영과 로컬 커밋을 자동으로 포함합니다.
- **기록 무게 분리 (`kb/` 4대 정규 폴더 배치 기준)**: 당일 운영 메모나 소규모 사실은 `kb/tracking/YYYY-MM-DD-work-tracking.md` 또는 기존 트랙(`kb/tracks/[슬러그]/`)에 경량 흡수하고, 장기 재사용 정본만 `kb/references/` · `kb/decisions/`에 새 문서로 신설합니다:
  - `kb/tracking/` (`type: Tracking`): 일자별 불변 업무 스냅샷 (`YYYY-MM-DD-work-tracking.md`)
  - `kb/tracks/` (`type: Track`): 핵심 업무 · 프로젝트 트랙별 폴더 (`kb/tracks/[슬러그]/index.md` + `overview.md`)
  - `kb/decisions/` (`type: Decision`): 업무 기준 · 전략 · 운영 의사결정 기록 (번복 시 `status: deprecated` + `superseded_by`)
  - `kb/references/` (`type: Reference`): 출처가 검증된 리서치 · 규정 · 기준표 아카이브
- **Claude Code `MEMORY.md` 이중 저장 방지**: Claude Code 사용 시 재사용 업무 지식 · 결정 · 기준은 외부 `MEMORY.md`로 분산 저장하지 않고, 모든 에이전트가 공유하는 단일 정본 `./kb/`로 일원화합니다.
- **Layer 2 데스크 프로파일 (`Evidence` vs. `Synthesis` · 선분리 후압축 · `archive/` 경계)**:
  - **`evidence` 원천 문서 불변 보호**: `kb/tracking/` 일자 스냅샷 · 녹취 · 감사 등 1차 원천(`evidence`, 또는 `x-garden-mutability: evidence` 표기 문서)은 요약 압축이나 무단 본문 삭제를 금지합니다.
  - **`synthesis` 허브 선분리 후압축 (`Extract-Before-Compress`)**: `kb/tracks/[슬러그]/overview.md`만 미보존 원천 기록을 연결된 세부 노트(Spoke)나 `archive/`에 먼저 분리한 뒤, 상단 날짜 패치(`>`) 적층 없이 고정 **5-섹션**(`Current Status` · `Canonical Links & Metrics` · `Active Workstreams` · `Key Decisions` · `Next Actions`)을 최신 사실 기준으로 덮어써 유지합니다. 대규모 재작성 시 세부 노트로 `Extract`를 기본값으로 적용하고 삭제 전 3줄 일상어 확인을 거칩니다.
  - 일회성 실행 명세 · QA 영수증은 `archive/runs/YYYY-MM/`에 보관하고 핵심 결정 · 결과만 `kb/`에 증류하며, 커진 `kb/log.md`는 `archive/logs/log-YYYY-Q1.md` 형태로 외부 로테이션합니다.
- 지식함 건강 감사 · 역링크 추적(`--links-to`) · 손실 검증(`--loss-check`) · 다건 이관 · 로그 로테이션은 [`okf-garden`](.agents/skills/okf-garden/SKILL.md)(`audit_okf.py`, `move_okf.py`)의 승인 게이트로 수행합니다.
- `kb/` 문서 작성 · 수정 시 `Concept 문서` + `index.md` 체인 + `kb/log.md`를 원자적으로 동기화하고, 아래 검증(`validate.py` `0 errors, 0 warnings` + `--loss-check` 손실 없음) 통과 후 로컬 Git에 커밋합니다 (`pre-commit`은 스테이징된 `kb/` 변경에 `--loss-check --staged --fail-on-evidence-only`를 자동 실행해 `evidence` 원천 삭제를 차단합니다):
  ```bash
  uv run --script .agents/skills/okf-generate/scripts/validate.py kb --strict
  uv run --script .agents/skills/okf-garden/scripts/audit_okf.py kb --loss-check --base HEAD
  ```
- `kb/` 문서 내부 링크는 항상 상대 경로(`./...`, `../...`)만 사용하며 호스트 절대 경로는 금지합니다.

### 2.4 `04 · 반복 줄이기 (Automate)`
- 2회 이상 검증된 반복 업무 절차는 `.agents/skills/[스킬명]/SKILL.md` 재사용 업무 매뉴얼(스킬)로 모듈화합니다. `.claude/skills`가 OS 네이티브 링크(macOS 심볼릭 링크 / Windows NTFS Junction)로 `.agents/skills`와 실시간 연결되어 있으므로 스킬 추가 · 수정 시 별도 수동 미러링이 필요 없습니다.
- `.env`의 선택형 MCP 설정을 갱신하거나 작업장 폴더 이동 후 링크 · 훅을 점검할 때만 `uv run --script scripts/sync_desk.py`를 실행합니다.
- **자율 위임 및 승인 경계 (Autonomy Boundary)**:
  - **에이전트 자율 수행**: 읽기 · 조회 · 분류 · 요약 · 로컬 초안 작성 · 분석 스크립트 실행 · `kb/` 정리
  - **사람 최종 승인 필수**: 원본 파일 수정/삭제 · 외부 메일/메신저 발송 · 실운영 DB 변경 · 결제/과금 · 원격 저장소 `git push`

### 2.5 `05 · 분업 지휘하기 (Orchestrate)`
- **역질문 원칙 (`Ask-Before-Assuming`)**: 목표 · 대상 독자 · 제약 조건 · 완료 기준이 모호할 때는 임의로 가정해 착수하지 않고, 가장 핵심적인 빈틈을 **최대 3개 이내의 간결한 질문**으로 먼저 확인합니다.
- 복합 과업은 한 번에 통째로 작성하지 않고 **`1장 기획서`**(목표 · 입력/출력 · 단계 분해)와 **`합격 기준표(체크리스트)`**를 먼저 수립합니다.
- 조사 · 작성 · 검수 역할을 분리하여 서브에이전트 또는 단계별 독립 검토로 실행하고, 합격 기준표를 통과한 결과물만 최종 제시합니다.

---

## 3. 4대 보안 · 개인정보 수칙(Security & Privacy Guard) 및 키 유출 5단계 비상 대응

### 3.1 4대 보안 · 개인정보 수칙
1. **개인정보 국외이전 원천 회피 (`개인정보보호법 제28조의8` · 사전 열 삭제 `Drop`)**:
   - 해외 서버 기반 상용 AI에서는 학습 제외(`Opt-out`) 설정 여부와 무관하게 식별 가능한 개인정보 전송 행위 자체가 `개인정보보호법 제28조의8(개인정보의 국외 이전)` 요건에 해당합니다.
   - 어설픈 마스킹에 기대지 않고, 분석에 불필요한 개인정보 열 자체를 사전에 **삭제(`Drop`)**한 사본만 투입합니다.
2. **결합 재식별 위험 조합 차단**:
   - 이름 · 주민등록번호 등 단일 식별자뿐 아니라 준식별자 결합(`소속 팀 + 직급 + 입사연도/생년`, `시·구·동 세부 주소 + 특이 거래액·일시`, `휴대전화 뒷자리 + 주문번호/이메일 아이디`, `공개 SNS 핸들 + 정산 단가`)으로 특정인이 역추적될 위험이 감지되면 즉시 작업을 중단하고 해당 열 삭제 또는 일련기호(`[주문_001]`, `[거래처_A]`) 치환을 안내합니다.
3. **API 비밀키 · 자격증명 AI 유입 차단 (`Credential Dual Lock`)**:
   - `.env` · `.env.local` · `.env.production` · `.dev.vars` · `*.pem` · `*.key` 등 실제 비밀키 파일은 에이전트가 열람 · 출력 · 코드 하드코딩하는 것을 절대 금지합니다.
   - 키 구조 안내가 필요할 때는 `.env.example` 빈칸 양식만 작성하고, 실제 비밀 값은 반드시 사람이 직접 로컬 `.env`에 입력합니다 (`.gitignore` + `.claude/settings.json` `permissions.deny` + `pre-commit` 다중 잠금 유지).
4. **클라우드 동기화 폴더 회피 및 Private 원격 원칙**:
   - 워크스페이스는 `OneDrive` · `iCloud` · `Dropbox` · `Google Drive` 동기화 경로 밖의 로컬 전용 폴더에서 운영합니다.
   - 노트북과 사무실 PC 간 동기화가 필요할 때만 본인/조직 전용 **Private GitHub** 저장소를 연결합니다 (Public 저장소 전환 금지).

### 3.2 비밀키 · 토큰 노출 시 5단계 골든타임 긴급 수습 런북
비밀키나 인증 토큰이 코드 · 문서 · 채팅창 · 메신저 등에 노출된 즉시 텍스트만 지우고 끝내지 말고 아래 5단계를 순서대로 실행합니다:

1. **`1단계 · 즉시 폐기 (Revoke / Delete)`**: 코드 수정보다 먼저 해당 서비스 관리 콘솔에서 노출된 키를 즉시 비활성화 · 폐기합니다.
2. **`2단계 · 연동 시스템 전수 파악 및 최소 권한 교체 (Rotate)`**: 폐기한 키를 사용하던 스크립트 · 웹 도구 · 자동화 작업을 전수 확인한 뒤, 최소 권한으로 재발급한 새 키를 `.env` 또는 배포 시크릿 저장소로만 주입합니다.
3. **`3단계 · 비인가 호출 · 과금 감사 로그 점검 (Audit & Billing Check)`**: 노출 시점부터 폐기 시각 사이의 이상 IP 접근, 비정상 대량 호출, 예기치 않은 과금 발생 여부를 서비스 감사 로그로 대조합니다.
4. **`4단계 · 저장소 흔적 제거 및 잠금 재검증`**: 공유 파일 · 메신저 첨부 회수 및 Git 커밋 히스토리 정리 후 `.gitignore`, `.claude/settings.json`, `scripts/check_desk.py` 차단 상태를 다시 점검합니다.
5. **`5단계 · 보안 담당 공유 및 운영 기준 갱신`**: 노출 경위 · 폐기 시각 · 로그 점검 결과를 사내 보안/IT 담당자에게 공유하고 재발 방지 기준을 `kb/`에 기록합니다.

---

## 4. 크로스플랫폼 및 Tri-Agent 운영 불변식 (Invariants)

- **Python 실행 단일화 (`uv`-Only)**: 시스템 `python` · `python3` · `pip` 직접 호출을 금지하고 반드시 `uv` (`uv run --script ...`, `uv run python ...`, `uv run --with [패키지] python ...`)로만 실행합니다.
- **OS 네이티브 Tri-Agent 라이브 링크 (`Zero-Drift Live Linking`)**:
  - 지침 정본은 `AGENTS.md` 단일 파일이며, `CLAUDE.md`는 macOS 심볼릭 링크 또는 Windows NTFS 하드링크(+ Git `HEAD` `@AGENTS.md` `--skip-worktree` 및 Git 훅 자동 복구)로 실시간 결합됩니다 (`GEMINI.md` 및 `.agents/departments/` 생성 금지).
  - 스킬 정본은 `.agents/skills/`이며, `.claude/skills`는 macOS 심볼릭 링크 또는 Windows NTFS Directory Junction(`.gitignore` 제외)으로 실시간 연결되어 스킬 추가 · 수정 시 별도 수동 미러링이 필요 없습니다.
- **새 PC 복제 또는 폴더 이동 시 자동 복구**: 다른 PC에 `git clone` 직후이거나 작업장 폴더 위치를 옮겨 `.claude/skills` 폴더가 열리지 않거나 `.git/hooks/pre-commit`이 없다면 첫 응답 전에 `uv run --script scripts/sync_desk.py --init`을 1회 실행해 OS 네이티브 링크와 보안 훅을 장착합니다.
- **상시 건강 진단**: 작업장 환경 · OS 링크 · 보안 · OKF v0.3 정합성 이상 여부는 언제든 아래 명령으로 점검합니다:
  ```bash
  uv run --script scripts/check_desk.py
  ```
