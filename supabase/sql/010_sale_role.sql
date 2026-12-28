-- Quyền SALE: chỉ đọc kết quả của bản thân và của PG mình phụ trách, qua hàm mb2_sale_data().
-- Mọi bảng dữ liệu khác bị chặn với tài khoản Sale bằng policy RESTRICTIVE. Admin, Trainer, Viewer giữ nguyên.
begin;
alter table public.mb2_access add column if not exists sale text;

create or replace function public.mb2_is_sale() returns boolean
language sql stable security definer set search_path to 'public' as $$
  select exists(select 1 from public.mb2_access
    where lower(email)=lower(coalesce(auth.jwt()->>'email','')) and role='sale')
$$;

do $$
declare t text;
begin
  foreach t in array array['mb2_hr_monthly','mb2_kpi_coaching','mb2_kpi_target','mb2_market_summary','mb2_media_area',
    'mb2_media_month','mb2_media_programs','mb2_media_staff','mb2_ocs','mb2_ocs_progress','mb2_ocs_tabs','mb2_pg_staff',
    'mb2_sync_log','mb2_test_online','mb2_trainers'] loop
    execute format('drop policy if exists "mb2 chan sale" on public.%I', t);
    execute format('create policy "mb2 chan sale" on public.%I as restrictive for all to authenticated using (not (select public.mb2_is_sale())) with check (not (select public.mb2_is_sale()))', t);
  end loop;
end $$;

-- View này chạy bằng quyền chủ sở hữu nên phải chặn Sale ngay trong view
create or replace view public.mb2_ocs_tabs_scoped as
  select month, tab, public.mb2_ocs_scope_data(data) as data, updated_at
  from public.mb2_ocs_tabs where not (select public.mb2_is_sale());

-- p_sale chỉ có tác dụng khi người gọi là Admin (để kiểm tra)
create or replace function public.mb2_sale_data(p_sale text default null) returns jsonb
language plpgsql stable security definer set search_path to 'public','extensions' as $$
declare
  em text := lower(coalesce(auth.jwt()->>'email',''));
  sn text; sa text; k text; pg jsonb; codes text[]; tol jsonb; ftf jsonb; shops jsonb; res jsonb;
begin
  if em='' then raise exception 'Can dang nhap'; end if;
  if p_sale is not null and exists(select 1 from mb2_admins where lower(email)=em) then sn := p_sale;
  else select sale, area into sn, sa from mb2_access where lower(email)=em and role='sale'; end if;
  k := mb2_norm(sn);
  if k='' then raise exception 'Tai khoan chua duoc gan Sale'; end if;

  select coalesce(jsonb_agg(to_jsonb(p) order by p.name),'[]'), coalesce(array_agg(p.code::text),'{}') into pg, codes
  from mb2_pg_staff p where mb2_norm(p.sale)=k and (sa is null or mb2_norm(p.area)=mb2_norm(sa));

  -- Test Online: ghép theo tên + khu vực; trùng tên trong cùng khu vực thì bỏ, không đoán
  select data into tol from mb2_media_month where month='all' and key='testol';
  with ros as (
    select (o-1)::text i, mb2_norm(e->>0) n, mb2_norm(e->>1) a, e->>2 t
    from jsonb_array_elements(coalesce(tol->'roster','[]')) with ordinality x(e,o)
  ), allpg as (
    select mb2_norm(name) n, mb2_norm(area) a, min(code::text) code, count(*) c from mb2_pg_staff
    where coalesce(status,'') !~* 'nghỉ|nghi|off' group by 1,2
  ), m as (
    select g.code, min(r.i) i from allpg g join ros r on r.n=g.n and r.a=g.a and r.t='PG'
    where g.c=1 and g.code=any(codes) group by g.code having count(*)=1
  ), me as (
    select min(i) i from ros where t='Sale' and n=k and (sa is null or a=mb2_norm(sa)) having count(*)=1
  )
  select jsonb_build_object('at',tol->'at','me',(select i is not null from me),'codes',coalesce((select jsonb_agg(code) from m),'[]'),
    'les',coalesce((select jsonb_agg(jsonb_build_object('lid',l->'lid','name',l->'name','camp',l->'camp',
      'me',(select l->'res'->me.i from me),
      'pg',coalesce((select jsonb_object_agg(m.code,l->'res'->m.i) from m where l->'res' ? m.i),'{}')) order by o)
      from jsonb_array_elements(coalesce(tol->'les','[]')) with ordinality y(l,o)),'[]')) into tol;

  -- FTF: shop mà PG của sale đang đứng, khớp đúng tên shop
  select data into ftf from mb2_media_month where month='all' and key='ftf_shops';
  select coalesce(jsonb_agg(s.o),'[]') into shops from (
    select (select jsonb_object_agg(c.v, r.e->(c.o::int-1)) from jsonb_array_elements_text(ftf->'cols') with ordinality c(v,o)
            where c.v in ('id','name','ch','area','trainer','status','plan','hc')) o
    from jsonb_array_elements(coalesce(ftf->'rows','[]')) r(e)) s
  where mb2_norm(s.o->>'name') in (select mb2_norm(shop) from mb2_pg_staff
    where code::text=any(codes) and coalesce(shop,'')<>'' and coalesce(status,'') !~* 'nghỉ|nghi|off');

  select jsonb_build_object('sale',sn,'area',coalesce(sa,(select min(area) from mb2_pg_staff where code::text=any(codes))),
    'pgs',pg,'tol',tol,
    'ftf',(select jsonb_build_object('name',data->'name','start',data->'start','end',data->'end','at',data->'source_at','shops',shops)
           from mb2_media_month where month='all' and key='ftf'),
    'programs',(select coalesce(jsonb_agg(to_jsonb(x)),'[]') from mb2_media_programs x),
    'staff',(select coalesce(jsonb_agg(to_jsonb(x)),'[]') from mb2_media_staff x where x.employee_code::text=any(codes)),
    'myStaff',(select coalesce(jsonb_agg(to_jsonb(x)),'[]') from mb2_media_staff x
      where mb2_norm(x.full_name)=k and not exists(select 1 from mb2_pg_staff p where p.code::text=x.employee_code::text) and (sa is null or mb2_norm(x.area)=mb2_norm(sa))),
    'cfg',(select coalesce(jsonb_object_agg(q.month,q.p),'{}') from (
        select c.month, (select jsonb_object_agg(e.key,e.value-'targets'-'targetBy') from jsonb_each(c.data->'programs') e) p
        from mb2_media_month c where c.key='cfg') q),
    'demo',(select coalesce(jsonb_object_agg(d.month,jsonb_build_object('pkey',d.data->'pkey','rows',
        coalesce((select jsonb_agg(r) from jsonb_array_elements(d.data->'rows') r where r->>'code'=any(codes)),'[]'))),'{}')
        from mb2_media_month d where d.key='demo')) into res;
  return res;
end $$;

revoke all on function public.mb2_sale_data(text) from public, anon;
revoke all on function public.mb2_is_sale() from public;
grant execute on function public.mb2_sale_data(text) to authenticated;
grant execute on function public.mb2_is_sale() to authenticated, anon, service_role;
commit;
