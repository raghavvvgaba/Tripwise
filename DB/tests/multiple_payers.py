"""Multiple-payer expense checks for 18_multiple_payers.sql against isolated PostgreSQL.

Run with: LC_ALL=C TMPDIR=/tmp python3 -I DB/tests/multiple_payers.py
"""
from pathlib import Path
import subprocess
import tempfile

DB = Path(__file__).resolve().parents[1]
A, B, C, OUTSIDER = [f"00000000-0000-0000-0000-{i:012d}" for i in range(1, 5)]
GROUP = "00000000-0000-0000-0000-000000000100"
PORT = "55440"


def run_checks(socket):
    def sql(statement, actor=None, expected_error=None):
        prefix = "set time zone 'UTC';\n"
        if actor is not None:
            prefix += f"set role authenticated; set request.jwt.claim.sub = '{actor}';\n"
        result = subprocess.run(
            ["psql", "-X", "-qAt", "-h", socket, "-p", PORT, "-d", "postgres", "-v", "ON_ERROR_STOP=1"],
            input=prefix + statement, text=True, capture_output=True,
        )
        if expected_error:
            assert result.returncode != 0 and expected_error in result.stderr, result.stderr
        else:
            assert result.returncode == 0, result.stderr
        return result.stdout.strip()

    def old_create(actor, amount, paid_by):
        return sql(f"select public.create_group_expense('{GROUP}', 'Old', {amount}, '{paid_by}', "
                   f"array['{A}','{B}','{C}']::uuid[], 'equal', current_date, null, '');", actor)

    def create(actor, amount, payer_ids, payer_amounts, expected_error=None):
        ids = ",".join(f"'{p}'" for p in payer_ids)
        amounts = ",".join(str(a) for a in payer_amounts)
        return sql(f"select public.create_group_expense_v2('{GROUP}', 'Food', {amount}, "
                   f"array[{ids}]::uuid[], array[{amounts}]::bigint[], "
                   f"array['{A}','{B}','{C}']::uuid[], 'equal', current_date, null, '');", actor, expected_error)

    def pay(actor, payer, recipient, amount, key, expected_error=None):
        return sql(f"select public.record_group_payment('{GROUP}', '{payer}', '{recipient}', {amount}, "
                   f"current_date, 0, '00000000-0000-0000-0001-{key:012d}', false);", actor, expected_error)

    sql("""
      create role anon;
      create role authenticated;
      create role service_role bypassrls;
      create schema auth;
      create table auth.users (id uuid primary key, raw_user_meta_data jsonb default '{}');
      create function auth.uid() returns uuid language sql stable as
        $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
      grant usage on schema auth to authenticated;
      create schema storage;
      create table storage.buckets (id text primary key, public boolean);
      create table storage.objects (id uuid primary key default gen_random_uuid(), bucket_id text, name text);
      alter table storage.objects enable row level security;
      create function storage.foldername(text) returns text[] language sql immutable as
        $$ select string_to_array($1, '/') $$;
      insert into storage.buckets values ('Group-cover-images', false);
    """)

    for migration in sorted(DB.glob("[0-9][0-9]_*.sql")):
        if migration.name.startswith("18_"):
            # An expense saved by the current app before the migration.
            sql(f"insert into auth.users(id) values ('{A}'), ('{B}'), ('{C}'), ('{OUTSIDER}');")
            sql(f"insert into public.groups(id,name,currency,created_by) values ('{GROUP}','Trip','INR','{B}');")
            sql(f"insert into public.group_members(group_id,user_id) values ('{GROUP}','{A}'), ('{GROUP}','{C}');")
            legacy = old_create(B, 3000, B)
        sql(migration.read_text())

    # Backfill: the existing expense has its single payer for the full amount.
    assert sql(f"select user_id || ':' || amount_minor from public.expense_payers where expense_id='{legacy}';") == f"{B}:3000"

    # Several payers; paid_by keeps the largest payer for older app builds.
    food = create(A, 3500, [A, B, C], [2500, 500, 500])
    assert sql(f"select count(*) from public.expense_payers where expense_id='{food}';") == "3"
    assert sql(f"select paid_by from public.expenses where id='{food}';") == A

    create(A, 3500, [A, B], [2500, 500], "Paid amounts must add up to the expense total")
    create(A, 3500, [A, OUTSIDER], [3000, 500], "Payer must belong to the group")
    create(A, 3500, [A, A], [3000, 500], "Payers must be unique group members")
    create(A, 3500, [A, B], [3500, 0], "Paid amounts must be more than zero")
    create(A, 3500, [], [], "Choose who paid")
    create(OUTSIDER, 3500, [A], [3500], "This group is unavailable")

    # Old builds can still add single-payer expenses, but cannot flatten multi-payer ones.
    old = old_create(C, 300, C)
    assert sql(f"select user_id || ':' || amount_minor from public.expense_payers where expense_id='{old}';") == f"{C}:300"
    sql(f"select public.update_group_expense('{GROUP}', '{food}', 'Food', 3500, '{A}', "
        f"array['{A}','{B}','{C}']::uuid[], 'equal', null, '', null);", A, "This expense has several payers")
    sql(f"select public.update_group_expense('{GROUP}', '{old}', 'Old', 600, '{B}', "
        f"array['{A}','{B}','{C}']::uuid[], 'equal', null, '', null);", B)
    assert sql(f"select user_id || ':' || amount_minor from public.expense_payers where expense_id='{old}';") == f"{B}:600"
    sql(f"select public.delete_group_expense('{GROUP}', '{old}');", B)
    assert sql(f"select count(*) from public.expense_payers where expense_id='{old}';") == "0"

    # Nets: legacy (B paid 3000, 1000 each) + food (A 2500, B 500, C 500; shares 1167/1167/1166)
    # A +333, B +1333, C -1666. Payment checks must use each payer's own amount.
    pay(C, C, B, 1334, 1, "Balances changed")
    pay(C, C, B, 1333, 2)
    pay(C, C, A, 334, 3, "Balances changed")
    pay(C, C, A, 333, 4)

    # Editing to a single payer replaces the payer rows.
    sql(f"select public.update_group_expense_v2('{GROUP}', '{food}', 'Food', 3500, "
        f"array['{C}']::uuid[], array[3500]::bigint[], array['{A}','{B}','{C}']::uuid[], 'equal', null, '', null);", A)
    assert sql(f"select user_id || ':' || amount_minor from public.expense_payers where expense_id='{food}';") == f"{C}:3500"
    assert sql(f"select paid_by from public.expenses where id='{food}';") == C

    # Only group members can read payer rows.
    assert sql("select count(*) from public.expense_payers;", A) == "2"
    assert sql("select count(*) from public.expense_payers;", OUTSIDER) == "0"
    sql("insert into public.expense_payers values (gen_random_uuid(), gen_random_uuid(), 1);", A, "permission denied")
    print("PASS: backfill, multi-payer create/edit, validation, old RPCs, delete cascade, payment balances and RLS")


with tempfile.TemporaryDirectory(prefix="tripwise-payers-") as temp:
    data = str(Path(temp) / "data")
    subprocess.run(["initdb", "-D", data, "-A", "trust", "--no-sync"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["pg_ctl", "-D", data, "-l", str(Path(temp) / "server.log"), "-o", f"-c listen_addresses='' -k {temp} -p {PORT}", "-w", "start"], check=True, stdout=subprocess.DEVNULL)
    try:
        run_checks(temp)
    finally:
        subprocess.run(["pg_ctl", "-D", data, "-m", "immediate", "-w", "stop"], check=True, stdout=subprocess.DEVNULL)
