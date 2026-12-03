import type { components } from "@docent/client";

import { type Result, UNREACHABLE } from "@/lib/action-result";

export type RatingBody = components["schemas"]["Rating"];

/**
 * A Visitor's rating of an answer from a Public Collection or the Widget (#119). Like their
 * questions, it goes from their browser straight to the API; the answer's id, sent only to
 * them, is what lets them rate it.
 */
export async function rateVisitorAnswer(
  visitor: { collectionId: string; apiUrl: string },
  answerId: string,
  rating: RatingBody,
): Promise<Result<null>> {
  const url =
    `${visitor.apiUrl}/public/${encodeURIComponent(visitor.collectionId)}` +
    `/answers/${encodeURIComponent(answerId)}/rating`;
  const post = () =>
    fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(rating),
    });
  try {
    let response = await post();
    if (response.status === 404) {
      // Rated the moment it finished: its Answer Log entry may be a moment behind.
      await new Promise((resolve) => setTimeout(resolve, 1000));
      response = await post();
    }
    if (response.ok) return { ok: true, value: null };
    if (response.status === 404) return { ok: false, message: "This answer can’t be rated any more." };
    return { ok: false, message: UNREACHABLE };
  } catch {
    return { ok: false, message: UNREACHABLE };
  }
}
