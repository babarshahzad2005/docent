"use client";

import { PinIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";

import {
  deleteConversation,
  exportConversation,
  updateConversation,
} from "@/app/conversations-actions";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  changedConversation,
  forgetConversation,
  rememberConversation,
} from "@/lib/conversation-changes";
import { download, fileName } from "@/lib/download";

const CONNECTION = "Can’t reach the server. Check your connection and try again.";

/**
 * A saved Conversation's title, with what its owner can do to it (#116): rename it, pin it to
 * the top of their list, or delete it.
 */
export function ConversationHeader({
  conversationId,
  title: initialTitle,
  pinned: initialPinned,
}: {
  conversationId: string;
  title: string;
  pinned: boolean;
}) {
  const router = useRouter();
  const [title, setTitle] = useState(() => changedConversation(conversationId)?.title ?? initialTitle);
  const [pinned, setPinned] = useState(
    () => changedConversation(conversationId)?.pinned ?? initialPinned,
  );
  const [renaming, setRenaming] = useState(false);
  const [pinning, setPinning] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const renameButton = useRef<HTMLButtonElement>(null);
  const returning = useRef(false);
  const problemId = useId();

  const togglePin = async () => {
    setPinning(true);
    setProblem(null);
    const result = await updateConversation(conversationId, { pinned: !pinned }).catch(() => null);
    setPinning(false);
    if (!result) return setProblem(CONNECTION);
    if (!result.ok) return setProblem(result.message);
    setPinned(result.value.pinned);
    setAnnouncement(
      result.value.pinned ? "Pinned to the top of your conversations." : "Unpinned.",
    );
    // The list updates in place: refreshing the page could lose an answer still arriving.
    rememberConversation(result.value);
  };

  const exportMarkdown = async () => {
    setExporting(true);
    setProblem(null);
    const result = await exportConversation(conversationId).catch(() => null);
    setExporting(false);
    if (!result) return setProblem(CONNECTION);
    if (!result.ok) return setProblem(result.message);
    download(result.value, `${fileName(title)}.md`, "text/markdown");
    setAnnouncement("Exported as a Markdown file.");
  };

  // Focus returns to Rename once it is back on the page (an animation frame can come before
  // React has put it back, on a busy machine, and focus would be lost).
  useEffect(() => {
    if (!renaming && returning.current) {
      returning.current = false;
      renameButton.current?.focus();
    }
  }, [renaming]);

  return (
    <div className="mx-auto flex w-full max-w-[40rem] flex-col gap-2 px-4 pt-6">
      {renaming ? (
        <RenameForm
          initial={title}
          onSave={async (next) => {
            const result = await updateConversation(conversationId, { title: next }).catch(
              () => null,
            );
            if (!result) return CONNECTION;
            if (!result.ok) return result.message;
            setTitle(result.value.title);
            returning.current = true;
            setRenaming(false);
            setAnnouncement(`Renamed to ${result.value.title}.`);
            rememberConversation(result.value);
            return null;
          }}
          onCancel={() => {
            returning.current = true;
            setRenaming(false);
          }}
        />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
          <p className="flex min-w-0 items-center gap-1.5 font-medium text-text-secondary">
            {pinned && (
              <>
                <PinIcon aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                <span className="sr-only">Pinned:</span>
              </>
            )}
            <span className="truncate" title={title}>
              {title}
            </span>
          </p>
          <div className="flex flex-wrap items-center gap-1">
            <Button
              ref={renameButton}
              variant="ghost"
              size="sm"
              aria-label={`Rename ${title}`}
              onClick={() => setRenaming(true)}
            >
              Rename
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={pinning}
              aria-describedby={problem ? problemId : undefined}
              onClick={() => void togglePin()}
            >
              {pinned ? "Unpin" : "Pin"}
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={exporting}
              aria-describedby={problem ? problemId : undefined}
              onClick={() => void exportMarkdown()}
            >
              {exporting ? "Exporting…" : "Export"}
            </Button>
            <DeleteConversation
              title={title}
              onDelete={async () => {
                const result = await deleteConversation(conversationId).catch(() => null);
                if (!result) return CONNECTION;
                if (!result.ok) return result.message;
                forgetConversation(conversationId);
                router.push("/");
                router.refresh();
                return null;
              }}
            />
          </div>
        </div>
      )}
      {problem && (
        <p id={problemId} role="alert" className="text-meta text-destructive">
          {problem}
        </p>
      )}
      <p role="status" className="sr-only">
        {announcement}
      </p>
    </div>
  );
}

function RenameForm({
  initial,
  onSave,
  onCancel,
}: {
  initial: string;
  /** Resolves to null once saved, or to a message saying why it wasn't. */
  onSave: (title: string) => Promise<string | null>;
  onCancel: () => void;
}) {
  const [value, setValue] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const inputId = useId();
  const problemId = useId();

  useEffect(() => {
    input.current?.focus();
    input.current?.select();
  }, []);

  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!value.trim()) return;
        setSaving(true);
        const failure = await onSave(value);
        setSaving(false);
        setProblem(failure);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          onCancel();
        }
      }}
    >
      <span className="flex min-w-0 flex-1 basis-56 flex-col gap-1">
        <label htmlFor={inputId} className="text-meta text-muted-foreground">
          Conversation title
        </label>
        <input
          ref={input}
          id={inputId}
          required
          maxLength={80}
          autoComplete="off"
          enterKeyHint="done"
          value={value}
          aria-invalid={problem ? true : undefined}
          aria-describedby={problem ? problemId : undefined}
          onChange={(event) => setValue(event.target.value)}
          className="h-9 rounded-md border border-border-strong bg-background px-2 text-foreground pointer-coarse:h-11"
        />
      </span>
      <Button type="submit" size="sm" disabled={saving || !value.trim()}>
        {saving ? "Saving…" : "Save"}
      </Button>
      <Button type="button" variant="ghost" size="sm" disabled={saving} onClick={onCancel}>
        Cancel
      </Button>
      {problem && (
        <p id={problemId} role="alert" className="w-full text-meta text-destructive">
          {problem}
        </p>
      )}
    </form>
  );
}

function DeleteConversation({
  title,
  onDelete,
}: {
  title: string;
  onDelete: () => Promise<string | null>;
}) {
  const [open, setOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        if (deleting) return;
        setOpen(next);
        setProblem(null);
      }}
    >
      <AlertDialogTrigger
        render={<Button variant="ghost" size="sm" aria-label={`Delete ${title}`} />}
      >
        Delete
      </AlertDialogTrigger>
      <AlertDialogContent>
        {/* Titles are often questions: quoted, their own "?" doesn't double up with this one. */}
        <AlertDialogTitle>Delete “{title}”?</AlertDialogTitle>
        <AlertDialogDescription>
          Its questions and answers are deleted. This can’t be undone.
        </AlertDialogDescription>
        {problem && (
          <p role="alert" className="text-destructive">
            {problem}
          </p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel disabled={deleting}>Cancel</AlertDialogCancel>
          <Button
            variant="destructive"
            disabled={deleting}
            onClick={async () => {
              setDeleting(true);
              const failure = await onDelete();
              if (failure) {
                setDeleting(false);
                setProblem(failure);
              }
              // On success the page moves to the Library; the dialog goes with it.
            }}
          >
            {deleting ? "Deleting…" : "Delete conversation"}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
