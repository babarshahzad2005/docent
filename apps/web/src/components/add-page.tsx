"use client";

import { LinkIcon } from "lucide-react";
import type React from "react";
import { useEffect, useId, useRef, useState } from "react";

import { addPage, type DocumentSummary } from "@/app/documents-actions";
import { Button } from "@/components/ui/button";

/**
 * "Add a page": paste a web page's address and the server fetches it once, as a snapshot,
 * to index like an uploaded file (#115). Opens a small form beside the upload button.
 */
export function AddPage({
  collectionId,
  onAdded,
  button,
}: {
  collectionId: string;
  /** The new Document, queued: the Library shows it and its progress. */
  onAdded: (document: DocumentSummary) => void;
  /** The "Add a page" button, where focus returns; the Library's, so it outlives this one. */
  button: React.RefObject<HTMLButtonElement | null>;
}) {
  const [open, setOpen] = useState(false);
  // Focus returns to the button once it is back on the page: an animation frame can come
  // before React has put it back on a busy machine, and then focus would be lost.
  const returning = useRef(false);
  useEffect(() => {
    if (!open && returning.current) {
      returning.current = false;
      button.current?.focus();
    }
  }, [open, button]);
  const close = () => {
    returning.current = true;
    setOpen(false);
  };
  return open ? (
    <PageForm
      collectionId={collectionId}
      onAdded={(document) => {
        close();
        onAdded(document);
      }}
      onCancel={close}
    />
  ) : (
    <Button ref={button} size="lg" variant="outline" onClick={() => setOpen(true)}>
      <LinkIcon aria-hidden="true" />
      Add a page
    </Button>
  );
}

function PageForm({
  collectionId,
  onAdded,
  onCancel,
}: {
  collectionId: string;
  onAdded: (document: DocumentSummary) => void;
  onCancel: () => void;
}) {
  const [url, setUrl] = useState("");
  const [adding, setAdding] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // The Collection has this page already: the User may keep both.
  const [duplicate, setDuplicate] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const inputId = useId();
  const problemId = useId();

  useEffect(() => input.current?.focus(), []);

  const add = async (allowDuplicate: boolean) => {
    setAdding(true);
    setProblem(null);
    const result = await addPage(collectionId, url.trim(), { allowDuplicate }).catch(() => null);
    setAdding(false);
    if (!result) {
      setProblem("Can’t reach the server. Check your connection and try again.");
      return;
    }
    if (!result.ok) {
      setProblem(result.message);
      setDuplicate(result.duplicate);
      requestAnimationFrame(() => input.current?.focus());
      return;
    }
    onAdded(result.value);
  };

  return (
    <form
      aria-label="Add a web page"
      className="flex w-full flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (url.trim()) void add(false);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && !adding) {
          event.preventDefault();
          onCancel();
        }
      }}
    >
      <span className="flex min-w-0 flex-1 basis-72 flex-col gap-1 text-left">
        <label htmlFor={inputId} className="text-meta text-muted-foreground">
          Web page address
        </label>
        <input
          ref={input}
          id={inputId}
          type="text"
          inputMode="url"
          enterKeyHint="go"
          autoCapitalize="none"
          autoComplete="url"
          spellCheck={false}
          required
          maxLength={2000}
          placeholder="https://"
          value={url}
          readOnly={adding}
          aria-invalid={problem && !duplicate ? true : undefined}
          aria-describedby={problem ? problemId : undefined}
          onChange={(event) => {
            setUrl(event.target.value);
            setProblem(null);
            setDuplicate(false);
          }}
          className="h-9 rounded-md border border-border-strong bg-background px-2 text-foreground pointer-coarse:h-11"
        />
      </span>
      {/* Kept together, so on a narrow row Cancel never wraps away from Add page. */}
      <span className="flex gap-2">
        <Button type="submit" size="sm" disabled={adding || !url.trim()}>
          {adding ? "Fetching…" : "Add page"}
        </Button>
        <Button type="button" variant="ghost" size="sm" disabled={adding} onClick={onCancel}>
          Cancel
        </Button>
      </span>
      {problem && (
        <div className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 text-left">
          <p
            id={problemId}
            role="alert"
            className={`text-meta ${duplicate ? "text-text-secondary" : "text-destructive"}`}
          >
            {problem}
          </p>
          {duplicate && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="-ml-2"
              disabled={adding}
              onClick={() => void add(true)}
            >
              Add it anyway
            </Button>
          )}
        </div>
      )}
    </form>
  );
}
