"use client";

import { useSyncExternalStore } from "react";

import type { ConversationSummary } from "@/app/conversations-actions";

/**
 * Conversations saved, renamed, pinned or deleted on this page since it loaded, so the
 * Conversations list (in the sidebar, and in the drawer however often it opens) shows them
 * without reloading the page, which would lose an answer still arriving.
 */
type Changes = { readonly [id: string]: ConversationSummary | "deleted" };

let changes: Changes = {};
// Saved on this page, newest first: they join the top of the list.
let saved: readonly string[] = [];
const listeners = new Set<() => void>();
let snapshot = { changes, saved };

function changed() {
  snapshot = { changes, saved };
  for (const listener of listeners) listener();
}

/** A Conversation saved, renamed, pinned or unpinned on this page. */
export function rememberConversation(conversation: ConversationSummary, isNew = false) {
  changes = { ...changes, [conversation.id]: conversation };
  if (isNew) saved = [conversation.id, ...saved.filter((id) => id !== conversation.id)];
  changed();
}

/** A Conversation deleted on this page. */
export function forgetConversation(id: string) {
  changes = { ...changes, [id]: "deleted" };
  changed();
}

const EMPTY = { changes: {} as Changes, saved: [] as readonly string[] };

/** The list as loaded, with this page's changes applied: pinned ones first, then the rest. */
export function useConversations(loaded: ConversationSummary[]): ConversationSummary[] {
  const current = useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => snapshot,
    () => EMPTY,
  );
  const latest = (conversation: ConversationSummary) => {
    const change = current.changes[conversation.id];
    return change === undefined ? conversation : change;
  };
  const loadedIds = new Set(loaded.map((conversation) => conversation.id));
  const all = [
    ...current.saved
      .filter((id) => !loadedIds.has(id))
      .map((id) => current.changes[id]),
    ...loaded.map(latest),
  ].filter((c): c is ConversationSummary => c !== undefined && c !== "deleted");
  // As the API orders them: pinned first, then the most recently updated.
  const newest = (a: ConversationSummary, b: ConversationSummary) =>
    Date.parse(b.updated_at) - Date.parse(a.updated_at);
  return [
    ...all.filter((c) => c.pinned).sort(newest),
    ...all.filter((c) => !c.pinned).sort(newest),
  ];
}

/**
 * The latest known title and pin of a Conversation changed on this page: a title bar shown
 * again from the browser's cache (Back) starts from these, not the older ones it was given.
 */
export function changedConversation(id: string): ConversationSummary | undefined {
  const change = changes[id];
  return change === "deleted" ? undefined : change;
}

/** For tests: forget every change. */
export function resetConversationChanges() {
  changes = {};
  saved = [];
  changed();
}
