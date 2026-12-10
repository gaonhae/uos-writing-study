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
  if (op === "logout") {
    await db.from("sessions").delete().eq("token_hash", await sha(token));
    return json({ ok: true });
  }
  return json({ error: "not_found" }, 404);
});
