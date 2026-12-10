create table learners (
  id uuid primary key default gen_random_uuid(),
  nickname text not null unique check (char_length(nickname) between 1 and 20),
  pin_hash text not null,
  fail_count int not null default 0,
  locked_until timestamptz,
  created_at timestamptz not null default now()
);
create table sessions (
  token_hash text primary key,
  learner_id uuid not null references learners(id) on delete cascade,
  expires_at timestamptz not null
);
create table progress (
  learner_id uuid primary key references learners(id) on delete cascade,
  state jsonb not null,
  updated_at timestamptz not null default now()
);
-- RLS on, no policies: only the Edge Function (service role) can touch data.
alter table learners enable row level security;
alter table sessions enable row level security;
alter table progress enable row level security;

-- Edge Function uses service_role; grant explicitly (new projects do not auto-grant)
grant usage on schema public to service_role;
grant all on all tables in schema public to service_role;
