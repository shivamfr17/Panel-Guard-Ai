create extension if not exists pg_cron;
create schema if not exists pgphone;
revoke all on schema pgphone from public, anon, authenticated;
create table pgphone.sessions (
 code text primary key, pc bytea unique not null, phone bytea unique,
 created timestamptz default now() not null,
 expires timestamptz default now()+interval '10 minutes' not null,
 state text default 'waiting' not null, pub text not null, modes jsonb not null,
 wrapped text, mode text, payload text
);
create table pgphone.budget (minute timestamptz primary key, hits int not null);
alter table pgphone.sessions enable row level security;
alter table pgphone.budget enable row level security;
select cron.schedule('purge-phone','* * * * *',$$
 delete from pgphone.sessions where expires <= now()
    or (state='waiting' and created < now()-interval '3 minutes');
 delete from pgphone.budget where minute < now()-interval '2 minutes';
$$);

create or replace function public.phone_link(p jsonb) returns jsonb
language plpgsql security definer set search_path='' as $$
declare
 a text := p->>'action';
 t bytea := sha256(convert_to(p->>'token','UTF8'));
 r pgphone.sessions%rowtype;
 c text;
 n int;
begin
 if coalesce(p->>'token','') !~ '^[0-9a-f]{64}$' or length(p::text)>2900000 then
   return '{"error":"Invalid request"}';
 end if;
 if a in ('open','join','lookup') then
   insert into pgphone.budget as b values(date_trunc('minute',now()),1)
   on conflict(minute) do update set hits=b.hits+1 returning hits into n;
   if n>60 then return '{"error":"Busy. Wait a minute and retry."}'; end if;
 end if;
 if a='open' then
   if length(p::text)>1300 or length(coalesce(p->>'pub',''))<>392
      or jsonb_typeof(p->'modes') is distinct from 'object'
      or (select count(*) from pgphone.sessions)>=20 then
      return '{"error":"Cannot start session"}';
   end if;
   loop
     c := lpad((('x'||substr(replace(gen_random_uuid()::text,'-',''),1,8))::bit(32)::bigint % 1000000)::text,6,'0');
     exit when not exists (select from pgphone.sessions where code=c);
   end loop;
   insert into pgphone.sessions(code,pc,pub,modes) values(c,t,p->>'pub',p->'modes');
   return jsonb_build_object('code',c);
 elsif a in ('join','lookup') then
   select * into r from pgphone.sessions where code=p->>'code' and state='waiting'
     and created>now()-interval '3 minutes' and expires>now() for update;
   if found then
     if a='lookup' then return jsonb_build_object('pub',r.pub,'modes',r.modes); end if;
     if length(coalesce(p->>'wrapped',''))=344 and p->>'pub'=r.pub and t<>r.pc then
       update pgphone.sessions set state='paired',phone=t,wrapped=p->>'wrapped' where code=r.code;
       return '{"ok":true}';
     end if;
   end if;
 elsif a in ('poll','approve','received','finish','close') then
   select * into r from pgphone.sessions where pc=t and expires>now() for update;
   if found then
     if a='close' then delete from pgphone.sessions where pc=t;
     elsif a='poll' then
       if r.state='waiting' and r.created<=now()-interval '3 minutes' then return '{"error":"Expired"}'; end if;
       return jsonb_build_object('state',r.state,'wrapped',r.wrapped,'mode',r.mode,
          'data',case when r.state='uploaded' then r.payload end);
     elsif a='approve' and r.state='paired' then
       update pgphone.sessions set state='approved',wrapped=null where pc=t;
     elsif a='received' and r.state='uploaded' then
       update pgphone.sessions set state='scanning',payload=null where pc=t;
     elsif a='finish' and r.state='scanning' and length(p->>'data') between 40 and 2800000 then
       update pgphone.sessions set state='ready',payload=p->>'data' where pc=t;
     else return '{"error":"Invalid operation"}';
     end if;
     return '{"ok":true}';
   end if;
 elsif a in ('status','send','ack') then
   select * into r from pgphone.sessions where phone=t and expires>now() for update;
   if found then
     if a='status' then
       return jsonb_build_object('state',r.state,'data',case when r.state='ready' then r.payload end);
     elsif a='send' and r.state='approved' and r.modes ? (p->>'mode')
        and length(p->>'data') between 40 and 2800100 then
       update pgphone.sessions set state='uploaded',mode=p->>'mode',payload=p->>'data' where phone=t;
       return '{"ok":true}';
     elsif a='ack' and r.state='ready' then
       delete from pgphone.sessions where phone=t;
       return '{"ok":true}';
     end if;
   end if;
 end if;
 return '{"error":"Session unavailable. Start again on the PC."}';
end $$;
revoke all on function public.phone_link(jsonb) from public,authenticated;
grant execute on function public.phone_link(jsonb) to anon;
