const BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";
const TEAM_ID = 1;

async function request(method, path, body) {
  let res;
  try {
    res = await fetch(BASE + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error(`서버(${BASE})에 연결할 수 없습니다. 백엔드가 실행 중인지 확인하세요.`);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.message || `요청 실패 (${res.status})`);
  return data;
}

export const api = {
  teamId: TEAM_ID,
  teamView: (lesson, teamId = TEAM_ID) => request("GET", `/api/teams/${teamId}?lesson=${lesson}`),
  evaluate: (outline) => request("POST", "/api/evaluate", { team_id: TEAM_ID, lesson: 3, outline }),
  chat: (body) => request("POST", "/api/chat", { team_id: TEAM_ID, ...body }),
  dashboard: (lesson) => request("GET", `/api/dashboard?lesson=${lesson}`),
  detail: (teamId, lesson) => request("GET", `/api/dashboard/${teamId}?lesson=${lesson}`),
  reset: (runMode) => request("POST", "/api/demo/reset", { confirm: "RESET_DEMO", run_mode: runMode }),
};
