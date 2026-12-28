-- Lưu chung cho cả team: giữ phần sửa tay của PG khi Sheet đồng bộ, kết quả KPI nhập tay, thêm Trainer.
begin;
-- 1. Ô sửa tay trên Hub. base = giá trị theo Sheet trước khi sửa; chỉ khi Sheet đổi khác base thì Sheet mới thắng.
create table if not exists public.mb2_pg_manual (
  code text not null, field text not null, value text, base text,
  by_email text, at timestamptz not null default now(), primary key (code, field)
);
alter table public.mb2_pg_manual enable row level security;
revoke all on public.mb2_pg_manual from public, anon, authenticated;
grant all on public.mb2_pg_manual to service_role;

create or replace function public.mb2_pg_staff_ghi_tay() returns trigger
language plpgsql security definer set search_path to 'public' as $$
declare em text := lower(coalesce(auth.jwt()->>'email','')); f text; o text; n text;
begin
  if em='' then return null; end if; -- máy đồng bộ, không phải người sửa
  if TG_OP='INSERT' then
    insert into mb2_pg_manual(code,field,value,base,by_email) values(new.code,'status',new.status,null,em)
    on conflict (code,field) do update set value=excluded.value, by_email=em, at=now();
    return null;
  end if;
  foreach f in array array['name','area','trainer','sale','channel','shop','shop_size','status'] loop
    o := nullif(trim(to_jsonb(old)->>f),''); n := nullif(trim(to_jsonb(new)->>f),'');
    if o is distinct from n then
      insert into mb2_pg_manual(code,field,value,base,by_email) values(new.code,f,n,o,em)
      on conflict (code,field) do update set value=excluded.value, by_email=em, at=now();
    end if;
  end loop;
  delete from mb2_pg_manual where code=new.code and value is not distinct from base;
  return null;
end $$;
revoke all on function public.mb2_pg_staff_ghi_tay() from public, anon, authenticated;
drop trigger if exists mb2_pg_staff_ghi_tay on public.mb2_pg_staff;
create trigger mb2_pg_staff_ghi_tay after insert or update on public.mb2_pg_staff
  for each row execute function public.mb2_pg_staff_ghi_tay();

-- 2. Kết quả KPI nhập tay (Workshop, Tư vấn AI, CVTV, PGs 3★, PGs Master). Target dùng bảng mb2_kpi_target có sẵn.
create table if not exists public.mb2_kpi_result (
  month text not null, trainer text not null, category text not null, val1 numeric, val2 numeric,
  updated_at timestamptz not null default now(), updated_by text default (auth.jwt()->>'email'),
  primary key (month, trainer, category)
);
alter table public.mb2_kpi_result enable row level security;
revoke all on public.mb2_kpi_result from public, anon;
grant select, insert, update, delete on public.mb2_kpi_result to authenticated;
grant all on public.mb2_kpi_result to service_role;
create or replace function public.mb2_thang_da_chot(m text) returns boolean
language sql stable security definer set search_path to 'public' as $$
  select coalesce((select (data->>m)='true' from mb2_media_month where month='all' and key='lock'),false) $$;
revoke all on function public.mb2_thang_da_chot(text) from public, anon;
grant execute on function public.mb2_thang_da_chot(text) to authenticated, service_role;
drop policy if exists "mb2 xem" on public.mb2_kpi_result;
drop policy if exists "mb2 admin ghi" on public.mb2_kpi_result;
drop policy if exists "mb2 trainer them" on public.mb2_kpi_result;
drop policy if exists "mb2 trainer sua" on public.mb2_kpi_result;
drop policy if exists "mb2 chan sale" on public.mb2_kpi_result;
create policy "mb2 xem" on public.mb2_kpi_result for select to authenticated using (public.mb2_can_see_trainer(trainer));
create policy "mb2 admin ghi" on public.mb2_kpi_result for all to authenticated
  using ((auth.jwt()->>'email') in (select email from public.mb2_admins)) with check ((auth.jwt()->>'email') in (select email from public.mb2_admins));
create policy "mb2 trainer them" on public.mb2_kpi_result for insert to authenticated
  with check (public.mb2_trainer_area() is not null and public.mb2_can_see_trainer(trainer) and not public.mb2_thang_da_chot(month));
create policy "mb2 trainer sua" on public.mb2_kpi_result for update to authenticated
  using (public.mb2_trainer_area() is not null and public.mb2_can_see_trainer(trainer) and not public.mb2_thang_da_chot(month))
  with check (public.mb2_trainer_area() is not null and public.mb2_can_see_trainer(trainer) and not public.mb2_thang_da_chot(month));
create policy "mb2 chan sale" on public.mb2_kpi_result as restrictive for all to authenticated
  using (not (select public.mb2_is_sale())) with check (not (select public.mb2_is_sale()));

-- 3. Admin thêm Trainer từ trang Cài đặt
drop policy if exists "mb2 admin ghi" on public.mb2_trainers;
create policy "mb2 admin ghi" on public.mb2_trainers for all to authenticated
  using ((auth.jwt()->>'email') in (select email from public.mb2_admins)) with check ((auth.jwt()->>'email') in (select email from public.mb2_admins));

-- 4. Giữ 21 PG đã gán tay ngày 28/12/2026 (Sheet đang để trống cột Trainer) và 1 PG đã chuyển Nghỉ
insert into public.mb2_pg_manual(code,field,value,base,by_email)
  select code,'trainer',trainer,null,'gan-tay-28-12' from public.mb2_pg_staff
  where updated_at >= '2026-12-28' and trainer is not null and code in ('16100065','21030101','22090140','23037584','23109257','24061239','24071548','24081674','25043792','25053907','25064202','25084725','25084729','26036086','26036150','26087483','26097682','26118316','26118323','26118324','26128458')
  on conflict do nothing;
insert into public.mb2_pg_manual(code,field,value,base,by_email)
  select code,'status',status,'Đang làm','gan-tay-28-12' from public.mb2_pg_staff where code='24081674' and status='Nghỉ' on conflict do nothing;
commit;
