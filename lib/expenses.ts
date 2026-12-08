import { supabase } from "@/lib/supabase";
import type { SharedExpense, SharedExpensePayer } from "@/types/shared-expense";

type ExpenseRow = {
  id: string;
  group_id: string;
  description: string;
  amount_minor: number;
  split_mode: "equal" | "exact";
  expense_date: string;
  note: string | null;
  created_by: string;
  created_at: string;
  updated_by: string | null;
  updated_at: string | null;
  expense_shares: { user_id: string; amount_minor: number }[];
  expense_payers: { user_id: string; amount_minor: number }[];
};

const EXPENSE_SELECT = "id, group_id, description, amount_minor, split_mode, expense_date, note, created_by, created_at, updated_by, updated_at, expense_shares(user_id, amount_minor), expense_payers(user_id, amount_minor)";

function toExpense(row: ExpenseRow): SharedExpense {
  return {
    id: row.id,
    groupId: row.group_id,
    description: row.description,
    amountMinor: row.amount_minor,
    payers: row.expense_payers.map((payer) => ({
      userId: payer.user_id,
      amountMinor: payer.amount_minor,
    })),
    splitMode: row.split_mode,
    expenseDate: row.expense_date,
    note: row.note,
    createdById: row.created_by,
    createdAt: row.created_at,
    updatedById: row.updated_by,
    updatedAt: row.updated_at,
    shares: row.expense_shares.map((share) => ({
      userId: share.user_id,
      amountMinor: share.amount_minor,
    })),
  };
}

export async function listGroupExpenses(groupId: string): Promise<SharedExpense[]> {
  const { data, error } = await supabase
    .from("expenses")
    .select(EXPENSE_SELECT)
    .eq("group_id", groupId)
    .order("expense_date", { ascending: false })
    .order("created_at", { ascending: false })
    .overrideTypes<ExpenseRow[], { merge: false }>();

  if (error) throw error;
  return (data ?? []).map(toExpense);
}

export async function getGroupExpense(groupId: string, expenseId: string): Promise<SharedExpense> {
  const { data, error } = await supabase
    .from("expenses")
    .select(EXPENSE_SELECT)
    .eq("group_id", groupId)
    .eq("id", expenseId)
    .single()
    .overrideTypes<ExpenseRow, { merge: false }>();

  if (error) throw error;
  return toExpense(data);
}

export type CreateGroupExpenseInput = {
  groupId: string;
  description: string;
  amountMinor: number;
  payers: SharedExpensePayer[];
  memberIds: string[];
  splitMode: "equal" | "exact";
  expenseDate: string;
  exactAmountsMinor: number[] | null;
  note: string;
};

export async function createGroupExpense(input: CreateGroupExpenseInput): Promise<string> {
  const { data, error } = await supabase.rpc("create_group_expense_v2", {
    p_group_id: input.groupId,
    p_description: input.description,
    p_amount_minor: input.amountMinor,
    p_payer_ids: input.payers.map((payer) => payer.userId),
    p_payer_amounts_minor: input.payers.map((payer) => payer.amountMinor),
    p_member_ids: input.memberIds,
    p_split_mode: input.splitMode,
    p_expense_date: input.expenseDate,
    p_exact_amounts_minor: input.exactAmountsMinor,
    p_note: input.note,
  });

  if (error) throw error;
  if (typeof data !== "string") throw new Error("The expense could not be saved.");
  return data;
}

export type UpdateGroupExpenseInput = Omit<CreateGroupExpenseInput, "expenseDate"> & {
  expenseId: string;
  expectedUpdatedAt: string | null;
};

export async function updateGroupExpense(input: UpdateGroupExpenseInput): Promise<void> {
  const { error } = await supabase.rpc("update_group_expense_v2", {
    p_group_id: input.groupId,
    p_expense_id: input.expenseId,
    p_description: input.description,
    p_amount_minor: input.amountMinor,
    p_payer_ids: input.payers.map((payer) => payer.userId),
    p_payer_amounts_minor: input.payers.map((payer) => payer.amountMinor),
    p_member_ids: input.memberIds,
    p_split_mode: input.splitMode,
    p_exact_amounts_minor: input.exactAmountsMinor,
    p_note: input.note,
    p_expected_updated_at: input.expectedUpdatedAt,
  });

  if (error) throw error;
}

export async function deleteGroupExpense(groupId: string, expenseId: string): Promise<void> {
  const { error } = await supabase.rpc("delete_group_expense", {
    p_group_id: groupId,
    p_expense_id: expenseId,
  });

  if (error) throw error;
}
