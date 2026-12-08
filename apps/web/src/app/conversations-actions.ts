"use server";

import type { components } from "@docent/client";

import { detail, type Result, SIGNED_OUT, UNREACHABLE } from "@/lib/action-result";
import { apiAsUser } from "@/lib/api";

export type ConversationSummary = components["schemas"]["ConversationSummary"];
export type AnswerRating = components["schemas"]["Rating"]["rating"];
export type RatingReason = NonNullable<components["schemas"]["Rating"]["reason"]>;

/** Rename the User's Conversation, or pin or unpin it. */
export async function updateConversation(
  conversationId: string,
  change: { title?: string; pinned?: boolean },
): Promise<Result<ConversationSummary>> {
  const caller = await apiAsUser();
  if (!caller) return { ok: false, message: SIGNED_OUT };
  const { data, error, response } = await caller.api.PATCH("/conversations/{conversation_id}", {
    headers: caller.headers,
    params: { path: { conversation_id: conversationId } },
    body: change,
  });
  if (data) return { ok: true, value: data };
  if (response.status === 422) return { ok: false, message: "Keep the title to 80 characters or fewer." };
  return { ok: false, message: detail(error) ?? problem(response.status) };
}

/** The User's Conversation as listed: its title as the server made it, and whether pinned. */
export async function getConversationSummary(
  conversationId: string,
): Promise<Result<ConversationSummary>> {
  const caller = await apiAsUser();
  if (!caller) return { ok: false, message: SIGNED_OUT };
  const { data, error, response } = await caller.api.GET("/conversations/{conversation_id}", {
    headers: caller.headers,
    params: { path: { conversation_id: conversationId } },
  });
  if (data) {
    const { id, title, pinned, created_at } = data;
    return { ok: true, value: { id, title, pinned, updated_at: created_at } };
  }
  return { ok: false, message: detail(error) ?? problem(response.status) };
}

/** Delete the User's Conversation and its answers. */
export async function deleteConversation(conversationId: string): Promise<Result<null>> {
  const caller = await apiAsUser();
  if (!caller) return { ok: false, message: SIGNED_OUT };
  const { error, response } = await caller.api.DELETE("/conversations/{conversation_id}", {
    headers: caller.headers,
    params: { path: { conversation_id: conversationId } },
  });
  if (response.ok) return { ok: true, value: null };
  return { ok: false, message: detail(error) ?? problem(response.status) };
}

/** Rate one of the User's answers thumbs up or down, replacing any earlier rating (#119). */
export async function rateAnswer(
  messageId: string,
  rating: components["schemas"]["Rating"],
): Promise<Result<null>> {
  const caller = await apiAsUser();
  if (!caller) return { ok: false, message: SIGNED_OUT };
  const put = () =>
    caller.api.PUT("/messages/{message_id}/rating", {
      headers: caller.headers,
      params: { path: { message_id: messageId } },
      body: rating,
    });
  let { error, response } = await put();
  if (response.status === 409) {
    // Rated the moment it finished: its Answer Log entry is a moment behind.
    await new Promise((resolve) => setTimeout(resolve, 1000));
    ({ error, response } = await put());
  }
  if (response.ok) return { ok: true, value: null };
  return { ok: false, message: detail(error) ?? problem(response.status) };
}

function problem(status: number): string {
  return status === 401 ? SIGNED_OUT : UNREACHABLE;
}

/** The User's Conversations whose title, questions or answers contain every word searched. */
export async function searchConversations(search: string): Promise<Result<ConversationSummary[]>> {
  const caller = await apiAsUser();
  if (!caller) return { ok: false, message: SIGNED_OUT };
  const { data, error, response } = await caller.api.GET("/conversations", {
    headers: caller.headers,
    params: { query: { search: search.slice(0, 200), limit: 50 } },
  });
  if (data) return { ok: true, value: data };
  return { ok: false, message: detail(error) ?? problem(response.status) };
}

/** The User's Conversation as Markdown, to download (#118). */
export async function exportConversation(conversationId: string): Promise<Result<string>> {
  const caller = await apiAsUser();
  if (!caller) return { ok: false, message: SIGNED_OUT };
  const { data, response } = await caller.api.GET("/conversations/{conversation_id}/export", {
    headers: caller.headers,
    params: { path: { conversation_id: conversationId } },
    parseAs: "text",
  });
  if (response.ok && typeof data === "string") return { ok: true, value: data };
  if (response.status === 404) return { ok: false, message: "That conversation doesn’t exist." };
  return { ok: false, message: problem(response.status) };
}

export type AnswerDebug = components["schemas"]["AnswerDebug"];

/** How one of the User's answers was grounded, for its debug panel (#120). */
export async function getAnswerDebug(messageId: string): Promise<Result<AnswerDebug>> {
  const caller = await apiAsUser();
  if (!caller) return { ok: false, message: SIGNED_OUT };
  const get = () =>
    caller.api.GET("/messages/{message_id}/debug", {
      headers: caller.headers,
      params: { path: { message_id: messageId } },
    });
  let { data, error, response } = await get();
  if (response.status === 404) {
    // Opened the moment it finished: its Answer Log entry may be a moment behind.
    await new Promise((resolve) => setTimeout(resolve, 1000));
    ({ data, error, response } = await get());
  }
  if (data) return { ok: true, value: data };
  return { ok: false, message: detail(error) ?? problem(response.status) };
}
