import type { components } from "@docent/client";

import { type Result, UNREACHABLE } from "@/lib/action-result";

type AnswerDebug = components["schemas"]["AnswerDebug"];

/**
 * How a Visitor's Demo Collection answer was grounded (#120). Like their questions, it goes
 * from their browser straight to the API, by the answer's id.
 */
export async function getVisitorAnswerDebug(
  visitor: { collectionId: string; apiUrl: string },
  answerId: string,
): Promise<Result<AnswerDebug>> {
  const url =
    `${visitor.apiUrl}/public/${encodeURIComponent(visitor.collectionId)}` +
    `/answers/${encodeURIComponent(answerId)}/debug`;
  try {
    let response = await fetch(url);
    if (response.status === 404) {
      // Opened the moment it finished: its Answer Log entry may be a moment behind.
      await new Promise((resolve) => setTimeout(resolve, 1000));
      response = await fetch(url);
    }
    if (response.ok) return { ok: true, value: (await response.json()) as AnswerDebug };
    if (response.status === 404) {
      return { ok: false, message: "How this was answered isn’t available any more." };
    }
    return { ok: false, message: UNREACHABLE };
  } catch {
    return { ok: false, message: UNREACHABLE };
  }
}
