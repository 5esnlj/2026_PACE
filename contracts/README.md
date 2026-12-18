# 거부기 JSON 계약 v1

Python 3.10 이상에서 압축을 풀고 다음 명령을 실행한다.

```sh
python -m pip install "jsonschema>=4.18,<5"
python validate.py
```

`contracts.json`의 $defs가 타입 사전이며 x-api와 x-agents가 호출 목록이다. examples.json에서 원하는 이름을 찾고 **payload 값만** 전송한다. contract는 검증용 이름이다. GET은 team_id를 경로에, lesson을 쿼리에 넣는다. POST는 JSON 본문으로 보낸다. seed_data.json은 초기 DB에 넣을 값이다. build.py를 수정한 후 python build.py로 JSON을 다시 만들 수 있다.

```python
from validate import load, validate
data = load("examples.json")["EvaluateRequest"]["payload"]
validate("EvaluateRequest", data)
```

## 화면별 연동

|경로|예시 접두어|사용법|
|---|---|---|
|POST /api/demo/reset|Reset|로컬 데모 DB에서만 실행한다. confirm과 run_mode를 확인하고 초기 데이터로 복원한다.|
|GET /api/teams/{team_id}|TeamView|3차시는 자기 개요를 로드한다. 4차시는 target에 상대 공개 글만 넣고 evaluation은 null로 둔다.|
|POST /api/evaluate|Evaluate|3차시 전용. 개요와 결과를 함께 저장하고 최신 평가 ID를 반환한다.|
|POST /api/chat|Chat|3차시는 evaluation_id와 feedback_id로 질문을 선택한다. 4차시는 target_outline_id와 mode로 분기한다.|
|GET /api/dashboard|Dashboard|차시별 최신 저장 상태를 조회한다. chat_turns는 학생 발화 수다.|
|GET /api/dashboard/{team_id}|Detail|같은 차시의 모둠 상세와 대화 내역을 반환한다. 4차시는 평가 점수 없이 활동을 표시한다.|

예시 순서는 Reset → TeamView → Evaluate → Chat → Dashboard → Detail이다. _4는 4차시용이며 ChatRequest_cross_examination과 ChatRequest_opponent_simulation은 추가 대화 모드다. 4차시 반대 입론과 질문은 message에 담는다. 4차시 교사 조회는 같은 형식에서 scores 또는 evaluation을 null로 두며 상대 모둠 점수를 복사하지 않는다. waiting은 활동 전, reviewing은 평가 후 대화 전, active는 대화 시작 후다.

## AI 호출

|이름|입력과 출력|처리|
|---|---|---|
|A|AInput → AOutput|원문 연결과 검증 대상 추출|
|B|BInput → BOutput|타당성, 적절성|
|C|CInput → COutput|자료 신뢰성, 출처별 확인|
|D|DInput → DOutput|반론의 공정성과 이해관계|
|E|EInput → EOutput|점수 취합, 거부기의 질문과 검토 목표|
|F|FInput → FOutput|선택한 피드백 또는 상대 공개 글에 대한 대화|

A 다음 B·C·D를 병렬 실행하고 E에 전달한다. F는 대화마다 독립 실행한다. 진단은 내부 저장하고 EOutput만 학생 평가 결과에 담는다. E는 B의 validity와 appropriateness, C의 reliability, D의 fairness를 그대로 복사한다. 0은 미충족, 1은 부분 충족, 2는 충족, null은 판단 보류다. path는 개요 기준 JSON Pointer다. 미작성 목록은 [], 미작성 반론과 재반박은 null이다. F는 정답이나 수정문을 쓰지 않고 한 번에 질문 하나를 우선한다. 4차시에는 학생이 발견한 문제부터 설명하게 한다.

## 검색과 저장 규칙

- 검색은 C 앞의 백엔드 도구다. 공개 자료에 한해 원문을 우선 조회하고 필요할 때 SearchRequest → SearchResponse를 사용한다. 검색 결과 중 원문을 확인한 항목만 hits로 전달한다. C의 citations는 제공한 URL에 한정한다. 직접 조사 원본이나 개인 식별 정보는 검색어로 보내지 않는다.
- simulated=true는 SIMULATED로 표시한다. 출처 누락은 MISSING_SOURCE, 원문 접근 실패는 UNVERIFIABLE이다. 검색 실패만으로 0점을 부여하지 않는다. 예시 검색은 빈 결과이며 실제 검색 API가 연결된 상태는 아니다.
- 서버에서 모둠 소유권, 현재 평가와 피드백의 연결, 원문 경로, 출처 ID, 공개 상대 글 ID를 확인한다. JSON Schema는 형식만 검사한다. 이전 평가를 참조하는 채팅은 409 STALE_CONTEXT로 거절한다. 최근 대화는 모둠·차시·평가 또는 대상 개요·모드별로 구분한다.
- live는 실제 생성, replay는 사전 저장 응답이다. 서버가 모드를 정한다. replay는 요청과 저장 예시가 다르면 409 REPLAY_MISS를 반환한다. 자동 전환하지 않는다. 생성 실패는 502 MODEL_FAILED, 잘못된 입력은 422 INVALID_INPUT이다. 오류 형식은 Error를 따른다.
- 교사 조회는 DB만 읽는다. 재평가 시 최신 결과를 표시한다. 버전 비교나 적응형 힌트 단계는 포함하지 않는다. 제공 자료는 모두 가상이다.
