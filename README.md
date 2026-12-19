# 거부기(Geobugi) 백엔드 — 시연용 프로토타입 (STEP 6~10)

Python · FastAPI · SQLite. JSON 입출력은 `contracts/contracts.json`(JSON Schema)을 그대로 따르며, 요청·응답 모두 서버에서 검증한다. 프론트엔드는 이 저장소에서 수정하지 않는다.

## 구성

```
backend/
  main.py            앱 생성, 오류 형식 {code, message}, CORS
  config.py          환경변수 → Settings (.env 지원)
  database.py        SQLite 스키마·시드·질의 (teams/outlines/evaluations/messages)
  routes/            student(GET teams, POST evaluate, POST chat), teacher(dashboard), demo(reset)
  services/          orchestrator(평가·대화 흐름), llm_client, search(외부 검색·원문 확인), replay, views
  agents/roles.py    에이전트(A~J) 호출과 서버 검증 규칙
  prompts/*.md       에이전트별 프롬프트
contracts/           JSON Schema, 예시, 시드 (원본 그대로)
tests/               pytest (모의 LLM·모의 검색, 실제 외부 호출 없음)
scripts/demo.py      실행 중인 서버로 시연 순서 1~7 자동 점검
```

### 에이전트 (평가 5종 + 대화 4종 + 표정 1종)

| | 역할 | 비고 |
|---|---|---|
| A | 구조 분석 | 개요 → 구조 |
| B | 논리 검토 | 타당성·적절성 점수 |
| C | 근거 검증 | 검색·원문 확인 결과로만 검증, 신뢰성 점수 |
| D | 관점·공정성 | 공정성 점수 |
| E | 피드백 정리 | 최대 3개, 점수는 서버가 B/C/D에서 복사 |
| F | 3차시 반론 대화 | `counterargument`. 학생이 고른 피드백으로 개요의 빈틈을 메우게 함 |
| G | 표정 | 최근 대화를 보고 거부기 표정 선택 |
| H | 4차시 비판적 읽기 | `critical_reading`. 상대 글의 약점을 원문 표현 → 이유 → 반대 논리 순으로 찾게 함 |
| I | 4차시 반대 신문 점검 | `cross_examination`. 학생이 만든 질문을 날카롭게 다듬게 함 |
| J | 4차시 상대 모둠 역할 | `opponent_simulation`. 상대 모둠이 되어 공개 글 내용으로만 존댓말로 답함 |

평가 흐름: A → (B ‖ 검색→C ‖ D) → E. 대화는 모드에 맞는 에이전트(F·H·I·J) 하나를 호출한 뒤 G로 표정을 정한다.
F·H·I는 공통 말투 `prompts/geobugi_persona.md`(깐깐하고 까칠한 코치, 마지막 문장은 `, 부기`로 끝냄)를 함께 쓴다. 말끝이 빠지면 서버가 붙이며, replay 응답에도 같은 규칙을 적용한다. J는 상대 모둠 역할이라 이 말투를 쓰지 않는다. 대화 에이전트에는 같은 맥락의 최근 메시지 12개(6번 주고받음)를 넘기고, 최근 답변이 연달아 질문이면 이번 답변은 판단으로 끝내도록 지시한다. 대화 에이전트 입출력 계약은 `FInput`/`FOutput`을 함께 쓴다.
외부 검색(Brave Search API 기본)은 개요가 인용한 공개 출처(web/document, 가상 자료 제외)만 대상으로 하며, 원문을 서버가 직접 가져와 확인한 페이지만 C가 인용할 수 있다. 사설망·비 http(s)·리다이렉트·대용량·비텍스트는 차단한다. 검색 실패 시 `UNVERIFIABLE`, 가상 자료는 `SIMULATED`(신뢰성 null).

교사 대시보드는 DB 조회만 하며 LLM·검색을 호출하지 않는다. 개요 버전 비교와 적응형 스캐폴딩은 구현하지 않았다.

### 에이전트 흐름

```mermaid
flowchart LR
    subgraph EV["POST /api/evaluate (3차시 개요 평가)"]
        direction LR
        O[학생 개요] --> A[A 구조 분석]
        A --> B[B 논리 검토]
        A --> S[외부 검색<br/>Brave + 원문 확인] --> C[C 근거 검증]
        A --> D[D 관점·공정성]
        B --> E[E 피드백 정리]
        C --> E
        D --> E
    end

    subgraph CH["POST /api/chat (대화)"]
        direction LR
        M{대화 모드} -->|3차시 counterargument| F[F 반론 대화]
        M -->|4차시 critical_reading| H[H 비판적 읽기]
        M -->|4차시 cross_examination| I[I 반대 신문 점검]
        M -->|4차시 opponent_simulation| J[J 상대 모둠 역할]
        F --> G[G 표정 선택]
        H --> G
        I --> G
        J --> G
    end

    E -->|평가·피드백 저장| DB[(SQLite)]
    E -.->|학생이 고른 피드백| F
    G -->|답변·표정·내부 판정 저장| DB
    DB -->|조회만| T[교사 대시보드]
```

- B·C·D는 A의 구조 분석을 받아 병렬로 실행된다. replay 모드에서는 LLM·검색 대신 저장된 예시 응답을 쓴다.
- 대화 에이전트는 같은 맥락의 최근 메시지 12개를 함께 받으며, F·H·I는 거부기 말투(`, 부기`)를 쓴다.

## 실행

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt   # 실행용 requirements.txt + pytest
Copy-Item .env.example .env        # 필요 시 수정
$env:ALLOW_DEMO_RESET = "true"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
```

(macOS/Linux: `source .venv/bin/activate` 후 동일하게 실행)

## 환경변수

| 이름 | 기본값 | 설명 |
|---|---|---|
| `RUN_MODE` | `replay` | `replay`(키 불필요 예비 시연) / `live`(실제 생성). 초기화 요청으로도 바꿀 수 있음 |
| `DB_PATH` | `./data/geobugi-demo.db` | SQLite 파일. 재시작해도 데이터 유지 |
| `ALLOW_DEMO_RESET` | `false` | `true`일 때만 `POST /api/demo/reset` 허용 |
| `FRONTEND_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | CORS 허용 출처 |
| `LLM_BASE_URL` | – | OpenAI 호환 Chat Completions 주소 (예: `https://api.openai.com/v1`) |
| `LLM_MODEL` / `LLM_API_KEY` | – | live에서 필수 |
| `SEARCH_API_KEY` | – | Brave Search API 키(`X-Subscription-Token`). 없으면 출처 URL 원문 확인만 수행 |
| `SEARCH_API_URL` | Brave 웹 검색 | 비워 두면 `https://api.search.brave.com/res/v1/web/search` |
| `LLM_TIMEOUT_SECONDS` / `SEARCH_TIMEOUT_SECONDS` | 25 / 6 | 시간 제한 |

키는 코드·로그·저장소에 남기지 않는다(`.env`는 git 제외). live에서 키가 없거나 실패하면 `502 MODEL_FAILED`를 반환하며 replay로 자동 전환하지 않는다.

## 모드

- **replay**: `contracts/examples.json`의 시연 입력과 일치할 때만 저장된 결과를 반환한다. 서버 검증·DB 저장 경로는 live와 같다. 일치하지 않으면 `409 REPLAY_MISS`(저장 안 함). 외부 호출 없음.
- **live**: 위 에이전트(A~J)와 외부 검색을 사용한다.
- 응답의 `origin`(`live`/`replay`)으로 구분되며 교사 화면에도 표시된다.

## API

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/api/teams/{team_id}?lesson=3\|4` | 학생 화면 데이터 (team 1만) |
| POST | `/api/evaluate` | 개요 평가 (3차시) |
| POST | `/api/chat` | 3차시 반론 / 4차시 3개 모드 대화 |
| GET | `/api/dashboard?lesson=` | 교사 대시보드 |
| GET | `/api/dashboard/{team_id}?lesson=` | 모둠 상세 |
| POST | `/api/demo/reset` | 데모 초기화 (`{"confirm":"RESET_DEMO","run_mode":"replay"}`) |

오류: `422 INVALID_INPUT`, `404 NOT_FOUND`, `409 STALE_CONTEXT / REPLAY_MISS`, `403 RESET_DISABLED`, `502 MODEL_FAILED`.
시드 평가 ID가 102–104이므로 첫 평가는 `evaluation_id: 105`가 된다(예시 문서의 101과 다름). 대화 요청에는 응답으로 받은 ID를 사용한다.

### Upstage Solar Pro 4 연결

`.env` (모든 에이전트가 같은 모델을 사용):

```
RUN_MODE=live
LLM_BASE_URL=https://api.upstage.ai/v1
LLM_MODEL=solar-pro-4
LLM_API_KEY=up_xxxxxxxx
LLM_TIMEOUT_SECONDS=60
```

단계별 점검 (PowerShell, 서버 없이):

```
.\.venv\Scripts\python.exe scripts\check_llm.py          # 연결 + 에이전트 A
.\.venv\Scripts\python.exe scripts\check_llm.py --all    # A~J 전체
.\.venv\Scripts\python.exe scripts\check_llm.py --search # Brave 검색 키 점검(LLM 불필요)
```

> 시드의 A모둠 개요는 가상 설문(`S1`, simulated)만 인용하므로 검색 대상이 아니며 신뢰성은 규칙상 항상 null(판단 보류)입니다.
> 검색 검증을 시연하려면 개요가 실제 공개 출처(`kind: web/document`, `simulated: false`)를 인용해야 합니다.

서버로 확인: `ALLOW_DEMO_RESET=true`로 서버 실행 → `.\.venv\Scripts\python.exe scripts\demo.py --mode live`.
Solar Pro 4는 추론(reasoning)이 기본 꺼져 있어 JSON 응답을 그대로 사용합니다.

### 테스트

> 명령어만 복사하세요. ` ``` ` 줄까지 PowerShell에 붙여넣으면 `CommandNotFoundException`이 납니다.
> `scripts\demo.py`는 서버가 **다른 터미널에서 실행 중**(`ALLOW_DEMO_RESET=true`)이어야 합니다.

```powershell
.\.venv\Scripts\python.exe -m pytest -q                      # 모의 LLM/검색 39개, 키 불필요
.\.venv\Scripts\python.exe scripts\demo.py --mode replay     # 실행 중인 서버로 시연 점검
.\.venv\Scripts\python.exe contracts\validate.py             # 계약 예시 검증
```

수동 호출 예 (PowerShell):

```powershell
$b = "http://127.0.0.1:8000"
Invoke-RestMethod -Method Post "$b/api/demo/reset" -ContentType "application/json" -Body '{"confirm":"RESET_DEMO","run_mode":"replay"}'
Invoke-RestMethod "$b/api/dashboard?lesson=3"
```

`evaluate`/`chat` 본문은 `contracts/examples.json`의 `EvaluateRequest`, `ChatRequest*` payload를 사용한다.

## 시연 순서

1. `POST /api/demo/reset` (replay 또는 live) 후 교사 대시보드(3차시): 4개 모둠, 대화 0회, A모둠 waiting.
2. A모둠 개요 평가 → 점수 1 / null / 1 / 1, 첫 피드백 `/claim`.
3. 3차시 반론 대화 1회.
4. 대시보드 갱신: A모둠 active, 대화 1회. 상세에서 대화 확인.
5. 4차시: 비판적 읽기 → 교차질문 → 상대 입장 시뮬레이션 (대상은 공개된 2번 개요).
6. 4차시 대시보드: A모둠 대화 3회, 점수 없음.
7. 3차시 기록이 4차시와 섞이지 않음을 확인.

장애 시: 실제 생성이 실패하면 `reset`으로 `run_mode: "replay"`를 지정해 예비 시연으로 전환한다.

## 검증 범위

pytest 39개, replay 시연(`scripts/demo.py --mode replay`)과 Upstage Solar Pro 4 실제 생성(`scripts/check_llm.py --all`, `scripts/demo.py --mode live`)을 통과했다. 외부 검색(Brave)은 키를 아직 넣지 않아 모의 서버로만 검증했다. 실제 사용 전 소량으로 시험 호출을 권장한다.

## 프론트엔드 (React) 와 표정 Agent (G)

학생 화면(3·4차시)과 교사 대시보드를 `frontend/`(Vite + React)에서 제공합니다. 로고와 표정 이미지는 `frontend/public/turtle/`에 있습니다.

```powershell
# 터미널 1: 백엔드
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
# 터미널 2: 프론트엔드 (PowerShell 정책 오류가 나면 npm.cmd 사용)
cd frontend
npm.cmd install
npm.cmd run dev      # http://localhost:5173
```

- 프런트엔드는 `/api` 요청을 Vite 프록시로 `http://127.0.0.1:8000` 백엔드에 넘깁니다. 다른 백엔드를 직접 부르려면 `frontend/.env`의 `VITE_API_BASE`를 채웁니다.
- **링크로 공유(VS Code 포트 포워딩)**: 백엔드(8000)와 프런트엔드(5173)를 모두 켠 뒤, VS Code 아래쪽 패널 **포트(Ports)** 탭 → **포트 전달(Forward a Port)** → `5173` 입력. 생성된 `https://…-5173.….devtunnels.ms` 주소를 공유합니다. 다른 사람이 로그인 없이 열게 하려면 그 줄을 우클릭해 **포트 표시 유형 → Public**으로 바꿉니다. 8000은 전달하지 않아도 됩니다.
- Agent **G**는 최근 대화를 보고 거부기의 표정을 고릅니다. `POST /api/chat` 응답에 `expression` 필드
  (`neutral|happy|angry|sad|curious|proud|shocked`)가 추가되었고, 프론트가 같은 이름의 이미지를 보여 줍니다.
- live 모드에서 chat은 대화 에이전트(F·H·I·J 중 하나) → G 순으로 LLM을 2회 호출합니다. G가 실패하거나 잘못된 값을 내면 키워드 규칙으로 표정을 정하므로 대화는 끊기지 않습니다. replay 모드는 저장된 예시의 표정을 씁니다.
- replay 모드에서는 저장된 예시 문장만 응답하므로, 채팅창 위의 "예비 시연 문장" 버튼을 눌러 입력하세요.

### 화면 구성 (Figma `거부기 UI` 기준)

| 화면 | 내용 |
|---|---|
| S-01 | 논증 개요 쓰기 + 조사한 자료 → "거부기에게 점검받기" |
| S-02 | 전체 논증 피드백(4기준) · 문장별 피드백 · 내 개요 고치기 + 오른쪽 채팅 |
| S-03 / S-06 | "창 줄이기": 큰 거부기 표정 + 채팅만 보기 |
| S-04 | 상대 모둠(B모둠) 정책 제안 읽기 |
| S-05 | 상대 개요 · 거부기의 질문(비판적 읽기/반대 신문/상대 모둠 역할 선택) · 반대 입론과 질문 + 채팅 |
| T-01 / T-03 | 교사: 3·4차시 모둠별 활동 현황 (DB 저장 데이터만 조회) |
| T-02 / T-04 | 교사: 모둠 상세(제출 개요, 평가 결과, 대화 기록) |

- 화면 상단 가운데의 **시연 바**(Figma에는 없는 시연용 조작)로 학생/교사, 3/4차시를 바꾸고 데모를 초기화합니다.
- 화면은 1440px 데스크톱 시안 기준이며, 창이 1280px보다 좁으면 가로 스크롤됩니다.

## 배포: 백엔드 Render + 프런트엔드 Vercel

### 1) 백엔드 → Render

1. Render **New → Blueprint** → 이 GitHub 저장소 선택. 루트의 `render.yaml`대로 웹 서비스 `geobugi-backend`가 만들어집니다.
   (직접 만들 때: New → Web Service, Runtime Python, Build `pip install -r requirements.txt`, Start `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`)
2. 환경변수:

   | 이름 | 값 | 비고 |
   |---|---|---|
   | `RUN_MODE` | `replay` | live를 쓰려면 `live`와 `LLM_BASE_URL`·`LLM_MODEL`·`LLM_API_KEY`(·`SEARCH_API_KEY`) |
   | `ALLOW_DEMO_RESET` | `true` | 시연 바의 초기화용. 주소를 아는 누구나 초기화·모드 전환 가능 |
   | `FRONTEND_ORIGINS` | `https://<프로젝트>.vercel.app` | Vercel 주소(끝에 `/` 없이). 여러 개면 쉼표로 구분 |

   Python 버전은 `.python-version`(3.13)을 따릅니다.
3. 배포 후 `https://<서비스>.onrender.com/api/dashboard?lesson=3`이 JSON을 주는지 확인합니다.

### 2) 프런트엔드 → Vercel

1. Vercel **New Project** → 같은 저장소 선택 → **Root Directory를 `frontend`로 지정**. Framework Preset은 Vite(자동 감지), 빌드 설정은 기본값.
2. 환경변수 `VITE_API_BASE` = `https://<서비스>.onrender.com` (빌드 때 들어가므로 바꾸면 **재배포** 필요).
3. 배포된 Vercel 주소를 Render의 `FRONTEND_ORIGINS`에 넣고 저장(Render가 자동 재시작).

### 주의

- **Render 무료 플랜은 15분간 요청이 없으면 잠들고, 그때 SQLite 파일이 지워져 시드 상태로 돌아갑니다.** 깨어날 때 약 1분 걸립니다. 재배포·재시작 때도 마찬가지입니다.
  시연 몇 분 전에 접속해 깨우고 초기화한 뒤 진행하세요. 서버가 하나라 깨어 있는 동안은 학생 기록이 교사 대시보드에 그대로 보입니다.
- 기록을 계속 보존하려면 유료 플랜(Starter 이상)으로 바꾸고 **Disk**를 추가해 마운트 경로를 `/var/data`로, 환경변수 `DB_PATH=/var/data/geobugi-demo.db`로 지정합니다.
- 브라우저에 `서버(...)에 연결할 수 없습니다`가 뜨면 `FRONTEND_ORIGINS`(CORS)와 `VITE_API_BASE` 주소를 확인하세요. Vercel 미리보기(Preview) 주소는 매번 달라 허용 목록에 없으면 막힙니다.
