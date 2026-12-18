"""테스트 도우미: 모의 LLM(OpenAI 호환), 모의 검색/원문 서버."""
import asyncio
import json
import re

import httpx

from backend import contracts


def ex(name):
    """examples.json의 payload."""
    return json.loads(json.dumps(contracts.load_json("examples.json")[name]["payload"]))


def chat_reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


class MockLLM:
    """agent별 응답을 돌려주고 호출 순서와 입력을 기록한다. 기본 응답은 examples.json의 출력이다."""

    def __init__(self):
        self.events = []  # ("start"|"end", agent)
        self.calls = []  # (agent, payload)
        self.systems = []  # (agent, system prompt)
        self.overrides = {}  # agent -> callable(payload) -> dict | str | httpx.Response
        self.fail_times = {}  # agent -> 앞으로 실패시킬 횟수 (잘못된 JSON)

    @property
    def count(self):
        return len(self.calls)

    def default(self, agent, payload):
        if agent in ("F", "H", "I", "J"):
            req = payload["request"]
            return {"reply": f"[{agent}:{req['lesson']}:{req['mode']}:h{len(payload['history'])}] 질문"}
        return ex(agent + "Output")

    async def __call__(self, request: httpx.Request):
        body = json.loads(request.content)
        user = body["messages"][1]["content"]
        agent = re.match(r"agent: (\w)", user).group(1)
        payload = json.loads(user.split("\n", 2)[2])
        self.calls.append((agent, payload))
        self.systems.append((agent, body["messages"][0]["content"]))
        self.events.append(("start", agent))
        await asyncio.sleep(0.03)
        self.events.append(("end", agent))
        if self.fail_times.get(agent, 0) > 0:
            self.fail_times[agent] -= 1
            return chat_reply("이건 JSON이 아닙니다")
        out = self.overrides[agent](payload) if agent in self.overrides else self.default(agent, payload)
        if isinstance(out, httpx.Response):
            return out
        return chat_reply(out if isinstance(out, str) else json.dumps(out, ensure_ascii=False))
