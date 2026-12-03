"use client";

import { ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { useId, useRef, useState } from "react";

import type { AnswerRating as Rating, RatingReason } from "@/app/conversations-actions";
import { Button } from "@/components/ui/button";
import type { Result } from "@/lib/action-result";
import type { RatingBody } from "@/lib/visitor-rating";

const CONNECTION = "Can’t reach the server. Check your connection and try again.";

const REASONS: Record<RatingReason, string> = {
  incorrect: "It’s wrong",
  incomplete: "It missed something",
  unsupported: "Its sources don’t say this",
  should_answer: "The documents do answer this",
  other: "Something else",
};

/**
 * Thumbs up or down on a finished answer (#119). A thumbs-down then asks why, with a few
 * reasons and an optional note. Rating again replaces the earlier rating.
 */
export function AnswerRating({
  rate,
  declined,
  initial,
  initialReason,
}: {
  /** Saves the rating: the User's own answer, or a Visitor's by its answer id. */
  rate: (rating: RatingBody) => Promise<Result<null>>;
  /** A Decline: "it should have answered" is the likely reason, not "it's wrong". */
  declined: boolean;
  initial?: Rating | null;
  initialReason?: RatingReason | null;
}) {
  const [rating, setRating] = useState<Rating | null>(initial ?? null);
  const [saving, setSaving] = useState(false);
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState<RatingReason | null>(initialReason ?? null);
  const noButton = useRef<HTMLButtonElement>(null);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const groupId = useId();
  const noteId = useId();
  const reasons: RatingReason[] = declined
    ? ["should_answer", "other"]
    : ["incorrect", "incomplete", "unsupported", "other"];

  // Back to "No" when the form closes, so keyboard focus isn't lost with it.
  const closeForm = () => {
    setAsking(false);
    requestAnimationFrame(() => noButton.current?.focus());
  };

  const save = async (next: Rating, why?: { reason: RatingReason | null; note: string }) => {
    if (saving) return;
    setSaving(true);
    setProblem(null);
    const result = await rate({
      rating: next,
      reason: why?.reason ?? null,
      note: why?.note.trim() || null,
    }).catch(() => null);
    setSaving(false);
    if (!result) return setProblem(CONNECTION);
    if (!result.ok) return setProblem(result.message);
    setRating(next);
    if (next === "up") {
      setAsking(false);
      setAnnouncement("Thanks for rating this answer helpful.");
    } else if (why) {
      closeForm();
      setAnnouncement("Thanks. Your feedback was sent.");
    } else {
      setAsking(true);
      setAnnouncement("Rated not helpful. You can say what was wrong.");
    }
  };

  return (
    <div className="flex flex-col gap-2">
      <div role="group" aria-labelledby={groupId} className="flex items-center gap-1">
        <span id={groupId} className="mr-1 text-meta text-muted-foreground">
          Was this helpful?
        </span>
        <Button
          variant="ghost"
          size="sm"
          aria-pressed={rating === "up"}
          aria-disabled={saving || undefined}
          onClick={() => void save("up")}
        >
          <ThumbsUpIcon aria-hidden="true" className={rating === "up" ? "fill-current" : undefined} />
          Yes
        </Button>
        <Button
          variant="ghost"
          size="sm"
          ref={noButton}
          aria-pressed={rating === "down"}
          aria-disabled={saving || undefined}
          // Already a thumbs-down: reopen the reasons rather than wipe the ones given.
          onClick={() => (rating === "down" ? setAsking(true) : void save("down"))}
        >
          <ThumbsDownIcon aria-hidden="true" className={rating === "down" ? "fill-current" : undefined} />
          No
        </Button>
      </div>
      {asking && (
        <form
          className="flex flex-col gap-3 rounded-lg border border-border p-3"
          onSubmit={(event) => {
            event.preventDefault();
            void save("down", { reason, note });
          }}
        >
          <fieldset className="flex flex-col gap-1">
            <legend className="mb-1 text-meta font-medium">What was wrong? (optional)</legend>
            {reasons.map((value) => (
              <label key={value} className="flex items-center gap-2 text-meta pointer-coarse:min-h-11">
                <input
                  type="radio"
                  name={`${groupId}-reason`}
                  value={value}
                  checked={reason === value}
                  onChange={() => setReason(value)}
                />
                {REASONS[value]}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-col gap-1">
            <label htmlFor={noteId} className="text-meta text-muted-foreground">
              Anything else? (optional)
            </label>
            <textarea
              id={noteId}
              maxLength={500}
              rows={2}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              className="rounded-md border border-border-strong bg-background px-2 py-1 text-foreground"
            />
          </div>
          <div className="flex gap-2">
            <Button type="submit" size="sm" aria-disabled={saving || undefined}>
              {saving ? "Sending…" : "Send feedback"}
            </Button>
            <Button type="button" variant="ghost" size="sm" onClick={closeForm}>
              Skip
            </Button>
          </div>
        </form>
      )}
      {problem && (
        <p role="alert" className="text-meta text-destructive">
          {problem}
        </p>
      )}
      <p role="status" className="sr-only">
        {announcement}
      </p>
    </div>
  );
}
