-- Đếm lượt đăng nhập thật của Trainer Hub. Bắt đầu từ 0 khi chạy file này.
-- Một lượt = một lần vào Hub; mở lại trong vòng 30 phút không tính thêm.
begin;
create table if not exists public.mb2_logins (
  id bigint generated always as identity primary key,
  email text not null,
  at timestamptz not null default now()
);
create index if not exists mb2_logins_email_at on public.mb2_logins (email, at desc);
-- Không có policy nào: chỉ đọc/ghi được qua hai hàm bên dưới
alter table public.mb2_logins enable row level security;
revoke all on public.mb2_logins from public, anon, authenticated;

create or replace function public.mb2_log_login() returns void
language plpgsql security definer set search_path to 'public' as $$
declare em text := lower(coalesce(auth.jwt()->>'email',''));
begin
  if em='' then raise exception 'Can dang nhap'; end if;
  perform pg_advisory_xact_lock(hashtext('mb2_login:'||em));
  insert into mb2_logins(email) select em
  where not exists(select 1 from mb2_logins where email=em and at > now()-interval '30 minutes');
end $$;

-- p_month dạng 2026-12, tính theo giờ Việt Nam. Chỉ Admin xem được.
create or replace function public.mb2_login_counts(p_month text) returns table(email text, name text, n bigint)
language plpgsql stable security definer set search_path to 'public' as $$
begin
  if not exists(select 1 from mb2_admins a where lower(a.email)=lower(coalesce(auth.jwt()->>'email',''))) then
    raise exception 'Chi Admin duoc xem';
  end if;
  return query select l.email, max(c.name)::text, count(*)
    from mb2_logins l left join mb2_access c on lower(c.email)=l.email
    where to_char(l.at at time zone 'Asia/Ho_Chi_Minh','YYYY-MM')=p_month group by l.email;
end $$;

revoke all on function public.mb2_log_login() from public, anon;
revoke all on function public.mb2_login_counts(text) from public, anon;
grant execute on function public.mb2_log_login() to authenticated;
grant execute on function public.mb2_login_counts(text) to authenticated;
commit;
