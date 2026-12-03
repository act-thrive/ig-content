-- Muse 動画の依頼（リール1本につき1行）
create table if not exists public.muse_requests (
  id bigserial primary key,
  week_start date not null,
  no int not null,
  post_id text not null unique,
  post_at timestamptz not null,
  pose text not null,
  hook_text text not null,
  prompt_ja text not null,
  prompt_en text not null,
  status text not null default 'sent'
    check (status in ('sent','received','applied','expired','failed')),
  reserved_at timestamptz,
  video_path text,
  line_message_id text,
  received_at timestamptz,
  applied_at timestamptz,
  error text,
  created_at timestamptz not null default now(),
  unique (week_start, no)
);
alter table public.muse_requests enable row level security;
-- ポリシーは作らない（service role だけが読み書きする）

-- 受け取った動画の置き場（非公開）
insert into storage.buckets (id, name, public)
values ('muse', 'muse', false)
on conflict (id) do nothing;
