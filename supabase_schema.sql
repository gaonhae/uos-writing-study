-- 대학글쓰기 학습 앱 — 랭킹 & 사용자 학습 기록 동기화 스키마
-- Supabase Dashboard > SQL Editor 에 그대로 붙여넣고 Run 하세요.

create extension if not exists pgcrypto;

-- 1. 사용자 테이블 (닉네임 + 4자리 PIN 해시 + 랭킹 지표 + 전체 학습 상태)
create table if not exists public.study_users (
  id uuid primary key default gen_random_uuid(),
  nickname text not null unique check (char_length(btrim(nickname)) between 2 and 12),
  pin_hash text not null check (char_length(pin_hash) >= 16),
  unique_correct_count integer not null default 0 check (unique_correct_count >= 0),
  total_solved integer not null default 0 check (total_solved >= 0),
  total_correct integer not null default 0 check (total_correct >= 0),
  accuracy numeric(5, 2) generated always as (
    case
      when total_solved > 0 then round((total_correct::numeric / total_solved::numeric) * 100, 2)
      else 0
    end
  ) stored,
  achieved_at timestamptz not null default now(),
  study_state jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 랭킹 조회 성능용 인덱스 (고유 맞춘 수 ↓, 정답률 ↓, 먼저 달성한 시각 ↑)
create index if not exists idx_study_users_ranking
  on public.study_users (unique_correct_count desc, accuracy desc, achieved_at asc);

-- 2. RLS 활성화 (직접 테이블 접근 차단 — 아래 SECURITY DEFINER RPC만 허용)
alter table public.study_users enable row level security;

revoke all on table public.study_users from anon, authenticated;

-- 3. RPC: 로그인 또는 신규 등록 (닉네임 + PIN 해시)
create or replace function public.auth_or_register_user(
  p_nickname text,
  p_pin_hash text
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_nick text := btrim(coalesce(p_nickname, ''));
  v_row public.study_users%rowtype;
begin
  if char_length(v_nick) < 2 or char_length(v_nick) > 12 then
    return jsonb_build_object(
      'ok', false,
      'error', 'INVALID_NICKNAME',
      'message', '닉네임은 2~12자로 입력해 주세요.'
    );
  end if;

  if coalesce(char_length(p_pin_hash), 0) < 16 then
    return jsonb_build_object(
      'ok', false,
      'error', 'INVALID_PIN',
      'message', '4자리 숫자 PIN을 입력해 주세요.'
    );
  end if;

  select * into v_row
  from public.study_users
  where nickname = v_nick;

  if not found then
    insert into public.study_users (nickname, pin_hash)
    values (v_nick, p_pin_hash)
    returning * into v_row;

    return jsonb_build_object(
      'ok', true,
      'is_new', true,
      'nickname', v_row.nickname,
      'unique_correct_count', v_row.unique_correct_count,
      'total_solved', v_row.total_solved,
      'total_correct', v_row.total_correct,
      'accuracy', v_row.accuracy,
      'achieved_at', v_row.achieved_at,
      'study_state', v_row.study_state
    );
  end if;

  if v_row.pin_hash <> p_pin_hash then
    return jsonb_build_object(
      'ok', false,
      'error', 'PIN_MISMATCH',
      'message', '이미 사용 중인 닉네임이거나 PIN이 일치하지 않습니다.'
    );
  end if;

  return jsonb_build_object(
    'ok', true,
    'is_new', false,
    'nickname', v_row.nickname,
    'unique_correct_count', v_row.unique_correct_count,
    'total_solved', v_row.total_solved,
    'total_correct', v_row.total_correct,
    'accuracy', v_row.accuracy,
    'achieved_at', v_row.achieved_at,
    'study_state', v_row.study_state
  );
end;
$$;

-- 4. RPC: 학습 기록 및 랭킹 점수 동기화
create or replace function public.sync_study_state(
  p_nickname text,
  p_pin_hash text,
  p_unique_correct_count integer,
  p_total_solved integer,
  p_total_correct integer,
  p_study_state jsonb
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  v_nick text := btrim(coalesce(p_nickname, ''));
  v_unique integer := greatest(0, coalesce(p_unique_correct_count, 0));
  v_solved integer := greatest(0, coalesce(p_total_solved, 0));
  v_correct integer := least(greatest(0, coalesce(p_total_correct, 0)), greatest(0, coalesce(p_total_solved, 0)));
  v_row public.study_users%rowtype;
begin
  select * into v_row
  from public.study_users
  where nickname = v_nick and pin_hash = p_pin_hash;

  if not found then
    return jsonb_build_object(
      'ok', false,
      'error', 'AUTH_FAILED',
      'message', '사용자 인증에 실패했습니다. 다시 로그인해 주세요.'
    );
  end if;

  update public.study_users
  set
    unique_correct_count = v_unique,
    total_solved = v_solved,
    total_correct = v_correct,
    -- 고유 맞춘 문제 수가 바뀔 때만 달성 시각 갱신 (동점자 선착순 공정성)
    achieved_at = case
      when unique_correct_count <> v_unique then now()
      else achieved_at
    end,
    study_state = coalesce(p_study_state, '{}'::jsonb),
    updated_at = now()
  where id = v_row.id
  returning * into v_row;

  return jsonb_build_object(
    'ok', true,
    'unique_correct_count', v_row.unique_correct_count,
    'accuracy', v_row.accuracy,
    'achieved_at', v_row.achieved_at,
    'updated_at', v_row.updated_at
  );
end;
$$;

-- 5. RPC: 전체 랭킹 조회 (PIN 해시 및 개인 학습 상태 비노출)
create or replace function public.get_leaderboard(
  p_limit integer default 100
)
returns table (
  rank bigint,
  nickname text,
  unique_correct_count integer,
  total_solved integer,
  total_correct integer,
  accuracy numeric,
  achieved_at timestamptz
)
language sql
security definer
set search_path = public
as $$
  select
    row_number() over (
      order by u.unique_correct_count desc, u.accuracy desc, u.achieved_at asc
    ) as rank,
    u.nickname,
    u.unique_correct_count,
    u.total_solved,
    u.total_correct,
    u.accuracy,
    u.achieved_at
  from public.study_users u
  order by u.unique_correct_count desc, u.accuracy desc, u.achieved_at asc
  limit least(greatest(coalesce(p_limit, 100), 1), 500);
$$;

grant execute on function public.auth_or_register_user(text, text) to anon, authenticated;
grant execute on function public.sync_study_state(text, text, integer, integer, integer, jsonb) to anon, authenticated;
grant execute on function public.get_leaderboard(integer) to anon, authenticated;
