// MB2 Trainer Hub: admin cấp quyền, tạo tài khoản, cấp lại mật khẩu.
// Chỉ email có trong bảng mb2_admins gọi được. Mật khẩu do máy chủ sinh, trả về đúng 1 lần, không ghi log.
import { createClient } from "npm:@supabase/supabase-js@2.45.4";

const ORIGIN = "https://dashboardtrainingmb2-code.github.io";
const CORS = {
  "Access-Control-Allow-Origin": ORIGIN,
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Vary": "Origin",
};
const AREAS = ["HA NOI", "QUANG NINH", "THANH HOA", "VINH"];
const ROLES = ["admin", "trainer", "viewer"];
class Bad extends Error {
  status: number;
  constructor(m: string, s = 400) { super(m); this.status = s; }
}
const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { ...CORS, "Content-Type": "application/json", "Cache-Control": "no-store" } });

function newPassword() {
  const pick = (abc: string, n: number) => {
    let o = "";
    const lim = 256 - (256 % abc.length);
    while (o.length < n) {
      const x = crypto.getRandomValues(new Uint8Array(1))[0];
      if (x < lim) o += abc[x % abc.length];
    }
    return o;
  };
  const low = "abcdefghjkmnpqrstuvwxyz", up = "ABCDEFGHJKMNPQRSTUVWXYZ", num = "23456789";
  return `${pick(up, 1)}${pick(low, 3)}-${pick(num, 4)}-${pick(low + num, 4)}`;
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  try {
    if (req.method !== "POST") throw new Bad("Không hỗ trợ.", 405);
    const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
    const ok = <T>(r: { data: T; error: { message: string } | null }) => {
      if (r.error) throw new Error(r.error.message);
      return r.data;
    };

    // 1. Xác thực người gọi rồi kiểm tra quyền admin
    // Token gửi trong body vì cổng "Verify JWT with legacy secret" không nhận token ES256
    const body = await req.json().catch(() => ({}));
    const token = String(body.token || "");
    if (!token) throw new Bad("Cần đăng nhập.", 401);
    const who = await db.auth.getUser(token);
    const me = (who.data?.user?.email || "").toLowerCase();
    if (who.error || !me) throw new Bad("Phiên đăng nhập hết hạn, đăng nhập lại.", 401);
    const admins = new Set(((ok(await db.from("mb2_admins").select("email")) || []) as { email: string }[]).map((x) => x.email.toLowerCase()));
    if (!admins.has(me)) throw new Bad("Chỉ Admin được dùng chức năng này.", 403);

    const allUsers = async () => {
      const out = [];
      for (let page = 1; page < 50; page++) {
        const { data, error } = await db.auth.admin.listUsers({ page, perPage: 200 });
        if (error) throw new Error(error.message);
        out.push(...data.users);
        if (data.users.length < 200) break;
      }
      return out;
    };

    const action = String(body.action || "");
    const email = String(body.email || "").trim().toLowerCase();

    if (action === "list") {
      const acc = new Map(((ok(await db.from("mb2_access").select("email,role,area,name")) || []) as any[]).map((a) => [a.email.toLowerCase(), a]));
      const users = await allUsers();
      return json({
        me,
        users: users.filter((u) => u.email).map((u) => {
          const e = u.email!.toLowerCase(), a = acc.get(e);
          return {
            email: e, name: a?.name || "", area: a?.area || "",
            role: admins.has(e) ? "admin" : a?.role === "trainer" ? "trainer" : "viewer",
            last: u.last_sign_in_at || null,
            must: u.user_metadata?.must_change === true,
            locked: !!((u as any).banned_until && Date.parse((u as any).banned_until) > Date.now()),
          };
        }),
      });
    }

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new Bad("Email không hợp lệ.");
    if (email === me) throw new Bad("Không tự đổi quyền hoặc mật khẩu của chính mình tại đây.");

    const setRole = async (name: string) => {
      const role = String(body.role || ""), area = String(body.area || "");
      if (!ROLES.includes(role)) throw new Bad("Quyền không hợp lệ.");
      // Trainer thiếu khu vực sẽ xem được toàn Miền, nên bắt buộc có khu vực
      if (role === "trainer" && !AREAS.includes(area)) throw new Bad("Chọn khu vực cho Trainer.");
      const row = { email, role, area: AREAS.includes(area) ? area : null, name: name || null };
      ok(await db.from("mb2_access").upsert(row, { onConflict: "email" }));
      if (role === "admin") ok(await db.from("mb2_admins").upsert({ email }, { onConflict: "email" }));
      else ok(await db.from("mb2_admins").delete().ilike("email", email.replace(/[\\%_]/g, "\\$&")));
    };
    const user = (await allUsers()).find((u) => (u.email || "").toLowerCase() === email);

    if (action === "create") {
      if (user) throw new Bad("Email này đã có tài khoản.");
      const name = String(body.name || "").trim().slice(0, 160);
      if (!name) throw new Bad("Nhập họ tên.");
      await setRole(name); // ghi quyền trước để tài khoản không bao giờ tồn tại mà thiếu giới hạn
      const password = newPassword();
      const { error } = await db.auth.admin.createUser({ email, password, email_confirm: true, user_metadata: { must_change: true } });
      if (error) {
        await db.from("mb2_admins").delete().eq("email", email);
        await db.from("mb2_access").delete().eq("email", email);
        throw new Error(error.message);
      }
      console.log("mb2-accounts", me, action, email);
      return json({ password });
    }

    if (!user) throw new Bad("Không tìm thấy tài khoản.", 404);
    if (action === "set_role") {
      const cur = ok(await db.from("mb2_access").select("name").eq("email", email).maybeSingle()) as { name?: string } | null;
      await setRole(cur?.name || String(body.name || "").trim().slice(0, 160));
    } else if (action === "reset_password") {
      const password = newPassword();
      const { error } = await db.auth.admin.updateUserById(user.id, { password, user_metadata: { ...user.user_metadata, must_change: true } });
      if (error) throw new Error(error.message);
      console.log("mb2-accounts", me, action, email);
      return json({ password });
    } else if (action === "set_locked") {
      const { error } = await db.auth.admin.updateUserById(user.id, { ban_duration: body.locked === true ? "876000h" : "none" });
      if (error) throw new Error(error.message);
    } else throw new Bad("Thao tác không hợp lệ.");
    console.log("mb2-accounts", me, action, email);
    return json({ ok: true });
  } catch (e) {
    if (e instanceof Bad) return json({ error: e.message }, e.status);
    console.error("mb2-accounts", (e as Error).message);
    return json({ error: "Lỗi máy chủ: " + (e as Error).message }, 500);
  }
});
