import { createClient } from "npm:@supabase/supabase-js@2";

const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
const PEPPER = Deno.env.get("PEPPER")!;
const ORIGIN = Deno.env.get("ALLOWED_ORIGIN") ?? "*";
const cors = {
  "Access-Control-Allow-Origin": ORIGIN,
  "Access-Control-Allow-Headers": "content-type, authorization",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const json = (b: unknown, s = 200) =>
  new Response(JSON.stringify(b), { status: s, headers: { ...cors, "content-type": "application/json" } });

async function sha(s: string) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map((x) => x.toString(16).padStart(2, "0")).join("");
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: cors });
  const body = await req.json().catch(() => ({}));
  const op = new URL(req.url).pathname.split("/").pop();

  if (op === "login") {
    const nickname = String(body.nickname ?? "").trim();
    const pin = String(body.pin ?? "");
    if (!nickname || nickname.length > 20 || !/^\d{4}$/.test(pin)) return json({ error: "bad_input" }, 400);
    const pinHash = await sha(`${PEPPER}:${nickname}:${pin}`);
    let { data: l } = await db.from("learners").select("*").eq("nickname", nickname).maybeSingle();
    if (!l) {
      const ins = await db.from("learners").insert({ nickname, pin_hash: pinHash }).select().single();
      if (ins.error) return json({ error: "create_failed", detail: ins.error.message }, 500);
      l = ins.data;
    } else {
      if (l.locked_until && new Date(l.locked_until) > new Date()) return json({ error: "locked" }, 429);
      if (l.pin_hash !== pinHash) {
        const n = l.fail_count + 1;
        await db.from("learners").update({
          fail_count: n % 5 === 0 ? 0 : n,
          locked_until: n % 5 === 0 ? new Date(Date.now() + 10 * 60_000).toISOString() : null,
        }).eq("id", l.id);
        return json({ error: "wrong_pin" }, 401);
      }
      await db.from("learners").update({ fail_count: 0, locked_until: null }).eq("id", l.id);
    }
    const token = crypto.randomUUID() + crypto.randomUUID();
    await db.from("sessions").insert({
      token_hash: await sha(token), learner_id: l.id,
      expires_at: new Date(Date.now() + 30 * 86400_000).toISOString(),
    });
    const { data: p } = await db.from("progress").select("state").eq("learner_id", l.id).maybeSingle();
    return json({ token, nickname, state: p?.state ?? null });
  }

  // token-authenticated ops
  const token = String(body.token ?? "");
  const { data: s } = await db.from("sessions").select("learner_id, expires_at")
    .eq("token_hash", await sha(token)).maybeSingle();
  if (!s || new Date(s.expires_at) < new Date()) return json({ error: "no_session" }, 401);

  if (op === "save") {
    const state = body.state;
    if (typeof state !== "object" || JSON.stringify(state).length > 500_000) return json({ error: "bad_state" }, 400);
    await db.from("progress").upsert({ learner_id: s.learner_id, state, updated_at: new Date().toISOString() });
    return json({ ok: true });
  }
  if (op === "ranking") {
    async function fetchAll<T>(table: string, cols: string): Promise<{ data: T[]; error: unknown }> {
      const pageSize = 1000;
      const out: T[] = [];
      for (let from = 0; ; from += pageSize) {
        const { data, error } = await db.from(table).select(cols).range(from, from + pageSize - 1);
        if (error) return { data: [], error };
        const chunk = (data ?? []) as T[];
        out.push(...chunk);
        if (chunk.length < pageSize) break;
      }
      return { data: out, error: null };
    }
    const [learnersRes, progressRes] = await Promise.all([
      fetchAll<{ id: string; nickname: string; created_at: string }>("learners", "id, nickname, created_at"),
      fetchAll<{ learner_id: string; state: Record<string, unknown>; updated_at: string }>("progress", "learner_id, state, updated_at"),
    ]);
    if (learnersRes.error || progressRes.error) {
      return json({ error: "ranking_query_failed" }, 500);
    }
    const progMap = new Map<string, { state: Record<string, unknown>; updated_at: string }>();
    for (const p of progressRes.data) {
      progMap.set(p.learner_id, { state: (p.state ?? {}) as Record<string, unknown>, updated_at: p.updated_at });
    }
    let meNickname = "";
    const rows = learnersRes.data.map((l) => {
      if (l.id === s.learner_id) meNickname = l.nickname;
      const prog = progMap.get(l.id);
      const st = prog?.state ?? {};
      const correctIds = (st.correctIds && typeof st.correctIds === "object")
        ? (st.correctIds as Record<string, unknown>)
        : null;
      let uniqueCorrect = 0;
      if (correctIds && Object.keys(correctIds).length > 0) {
        uniqueCorrect = Object.values(correctIds).filter(Boolean).length;
      } else if (st.leitner && typeof st.leitner === "object") {
        uniqueCorrect = Object.values(st.leitner as Record<string, { box?: number }>)
          .filter((x) => x && Number(x.box) >= 2).length;
      }
      const totalSolved = Math.max(0, Number(st.totalSolved) || 0);
      const totalCorrect = Math.min(totalSolved, Math.max(0, Number(st.totalCorrect) || 0));
      const accuracy = totalSolved > 0 ? Math.round((totalCorrect / totalSolved) * 1000) / 10 : 0;
      const achievedAt = (typeof st.uniqueAchievedAt === "string" && st.uniqueAchievedAt)
        ? st.uniqueAchievedAt
        : (prog?.updated_at || l.created_at);
      return {
        nickname: l.nickname,
        unique_correct_count: uniqueCorrect,
        total_solved: totalSolved,
        total_correct: totalCorrect,
        accuracy,
        achieved_at: achievedAt,
      };
    });
    rows.sort((a, b) => {
      if (b.unique_correct_count !== a.unique_correct_count) return b.unique_correct_count - a.unique_correct_count;
      if (b.accuracy !== a.accuracy) return b.accuracy - a.accuracy;
      return new Date(a.achieved_at).getTime() - new Date(b.achieved_at).getTime();
    });
    const ranked = rows.map((r, i) => ({ rank: i + 1, ...r }));
    const items = ranked.slice(0, 500);
    const meRow = meNickname ? (ranked.find((r) => r.nickname === meNickname) ?? null) : null;
    return json({ ok: true, me: meNickname, total: ranked.length, me_row: meRow, items });
  }
  if (op === "logout") {
    await db.from("sessions").delete().eq("token_hash", await sha(token));
    return json({ ok: true });
  }
  return json({ error: "not_found" }, 404);
});
