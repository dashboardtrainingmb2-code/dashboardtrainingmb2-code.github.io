-- Ảnh đại diện (u:email) và ảnh trang trí (p1..p3). Chỉ người đã đăng nhập xem được.
begin;
create table public.mb2_images (
  key text primary key check (key ~ '^(u:.+@.+|p[1-9])$'),
  data text not null check (data ~ '^data:image/jpeg;base64,[A-Za-z0-9+/=]+$' and length(data) <= case when key like 'u:%' then 80000 else 700000 end),
  pos integer not null default 50 check (pos between 0 and 100),
  name text, updated_at timestamptz not null default now(), updated_by text
);
alter table public.mb2_images enable row level security;
revoke all on public.mb2_images from public, anon;
grant select, insert, update, delete on public.mb2_images to authenticated;
grant all on public.mb2_images to service_role;
-- Tên lấy từ bảng phân quyền, người dùng không tự đặt được
create function public.mb2_images_ten() returns trigger
language plpgsql security definer set search_path to 'public' as $$
begin
  new.updated_at := now(); new.updated_by := auth.jwt()->>'email';
  new.name := case when new.key like 'u:%' then (select max(a.name) from mb2_access a where 'u:'||lower(a.email)=new.key) end;
  return new;
end $$;
revoke all on function public.mb2_images_ten() from public, anon, authenticated;
create trigger mb2_images_ten before insert or update on public.mb2_images for each row execute function public.mb2_images_ten();
create policy "mb2 xem" on public.mb2_images for select to authenticated using (true);
create policy "mb2 admin ghi" on public.mb2_images for all to authenticated
  using ((auth.jwt()->>'email') in (select email from public.mb2_admins)) with check ((auth.jwt()->>'email') in (select email from public.mb2_admins));
create policy "mb2 anh cua minh" on public.mb2_images for all to authenticated
  using (key='u:'||lower(auth.jwt()->>'email')) with check (key='u:'||lower(auth.jwt()->>'email'));
commit;
