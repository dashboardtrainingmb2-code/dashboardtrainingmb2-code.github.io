/* Chạy trên trang otraining (Nội bộ) khi admin bấm dấu trang: đọc kết quả Test Online MB2 bằng chính phiên đang mở rồi gửi sang Trainer Hub. Chỉ đọc, không sửa gì trên otraining. */
(async () => {
  const HUB = 'https://dashboardtrainingmb2-code.github.io', win = window.__hubWin;
  const box = document.createElement('div');
  box.style.cssText = 'position:fixed;right:20px;bottom:20px;z-index:99999;background:#016C38;color:#fff;padding:14px 18px;border-radius:12px;font:14px/1.5 sans-serif;max-width:340px;box-shadow:0 8px 30px #0004';
  document.body.appendChild(box);
  const say = t => { box.textContent = t; }, wait = ms => new Promise(r => setTimeout(r, ms));
  try {
    const btn = document.getElementById('apply-filters-btn');
    if (location.host !== 'otraining.io.vn' || !btn) throw new Error('Hãy mở trang Chiến dịch → Nội bộ của otraining rồi bấm lại.');
    if (!win) throw new Error('Trình duyệt chặn cửa sổ Trainer Hub. Cho phép cửa sổ bật lên rồi bấm lại.');
    say('Đang đọc Test Online từ otraining…');
    /* dùng lại đúng phần đầu yêu cầu mà trang tự gửi */
    const of = window.fetch; let H = null;
    window.fetch = function (u, o) { if (String(u).includes('/api/internal/') && o && o.headers) H = o.headers; return of.apply(this, arguments); };
    btn.click();
    for (let i = 0; i < 40 && !H; i++) await wait(250);
    window.fetch = of;
    if (!H) throw new Error('Trang chưa tải xong hoặc chưa đăng nhập. Tải lại trang rồi thử lại.');
    const get = async p => { const r = await of('/api' + p, { headers: H }); if (!r.ok) throw new Error('otraining báo lỗi ' + r.status); return r.json(); };
    const AREAS = ['HA NOI', 'QUANG NINH', 'THANH HOA', 'VINH'], les = [];
    for (const c of await get('/campaigns')) for (const l of await get(`/campaigns/${c.id}/lessons`)) les.push({ lid: l.id, cid: c.id, name: String(l.name).trim(), camp: String(c.name).trim(), res: {} });
    if (!les.length) throw new Error('Không thấy bài test nào.');
    const det = async (l, x) => (await get(`/internal/training-online/details?campaignId=${l.cid}&lessonId=${l.lid}&page=1&limit=2000&vung=MB2&activeStatus=1&${x}`)).data || [];
    const tr = {};
    for (const t of (await get('/filters/all-options')).trainers.filter(t => AREAS.includes(t.area)))
      for (const r of await det(les[0], `typeFilter=PG&trainerIds=${t.id}`)) (tr[r.full_name.trim()] = tr[r.full_name.trim()] || new Set()).add(t.full_name);
    const roster = [], idx = {}, n1 = v => Math.round((+v || 0) * 10) / 10;
    for (let i = 0; i < les.length; i++) {
      const l = les[i], used = {};
      say(`Đang đọc ${i + 1}/${les.length}: ${l.name}`);
      const packs = await Promise.all(AREAS.flatMap(a => ['PG', 'Sale'].map(async t => [a, t, await det(l, `typeFilter=${t}&areaFilter=${encodeURIComponent(a)}`)])));
      for (const [a, t, rows] of packs) for (const r of rows) {
        const nm = r.full_name.trim(), k = a + '|' + t + '|' + nm, u = used[k] = (used[k] || 0) + 1, k2 = k + '|' + u;
        if (!(k2 in idx)) { idx[k2] = roster.length; const s = t === 'PG' && tr[nm]; roster.push([nm, a, t, s && s.size === 1 ? [...s][0] : '']); }
        if (r.lan_lam > 0) l.res[idx[k2]] = [r.lan_lam, r.lan_max || 0, n1(r.diem_tb), n1(r.diem_tl)];
      }
    }
    say('Đang gửi sang Trainer Hub…');
    const data = { at: new Date().toISOString(), roster, les };
    const msg = await new Promise((ok, no) => {
      const t = setInterval(() => win.postMessage({ type: 'mb2-testol', data }, HUB), 1500), end = setTimeout(() => { clearInterval(t); no(new Error('Trainer Hub không phản hồi. Kiểm tra đã đăng nhập Hub bằng tài khoản Admin.')); }, 90000);
      addEventListener('message', e => { if (e.origin !== HUB || !e.data || e.data.type !== 'mb2-testol-ok') return; clearInterval(t); clearTimeout(end); e.data.error ? no(new Error(e.data.error)) : ok(e.data.msg); });
    });
    say('✓ ' + msg);
  } catch (e) { box.style.background = '#b3261e'; say('Không cập nhật được: ' + e.message); }
  setTimeout(() => box.remove(), 15000);
})();
