# Docent: core application flows

## Ask

```mermaid
flowchart TD
    q["Ask a question<br/>scoped to collections"] --> r["Retrieve and rerank<br/>filtered hybrid search"]
    r --> g["Generate<br/>stream with citations"]
    g --> v["Verify citations<br/>drop unsupported claims"]
    v --> a["Answer shown<br/>sources, thumbs, follow-up"]
    a --> c["Click a citation<br/>preview opens at passage"]
    a -. next question .-> q
    q -.-> e1["No docs in scope<br/>prompt to upload"]
    r -.-> e2["Weak match<br/>“not found” + closest sources"]
    g -.-> e3["Stream breaks<br/>keep partial, offer retry"]
    classDef exception fill:#fdecea,stroke:#c0392b,color:#000
    class e1,e2,e3 exception
```

Solid arrows: main path. Dotted: edge paths and the follow-up loop.

Saved Conversations: the owner renames one, pins it (pinned ones head the list, then the rest, each most recently active first), or deletes it after confirming; deleting removes its questions, answers and Citations, while its Answer Log entries stay, unlinked, for their 90 days. Export downloads it as Markdown: each question and answer, then its sources with their passages quoted, numbered as in the app; a passage the owner can no longer read is left out.

## Onboard

- Sign in (email/Google) → empty library, one CTA: upload
- Create collection → drop files → per-file status → ask
- Asking allowed while indexing: answers use indexed docs only, banner “3 of 12 indexing”

## Doc status

`uploading → queued → parsing → embedding → indexed`, or `failed` (reason, retry, remove)

- `uploading`: the browser is sending the file to storage; an upload never reported finished fails after an hour
- Bad file fails alone; batch continues
- Replace (from the Document, or when an upload's name matches one): chunk-hash diff, re-embed changed only; the Document answers as it is until the replacement is indexed, then they swap; one replacement at a time, identical content refused; a failed replacement shows why, with retry or dismiss; the Effective Date stays
- Delete: confirm → chunks + vectors purged together; old citations show “source removed”
- Move: to another Collection where the User is Owner or Editor (never the Demo); only Ready or Failed Documents with no replacement on the way; passages move with it, so retrieval follows at once and earlier citations open for whoever can read the new Collection; the same content already there is refused

## Share

- Owner invites email + role (Editor or Viewer) → copies the invite link and sends it themselves (Docent sends no email) → recipient signs in with that address → collection under “Shared with me”
- Signing in with the invited address is enough, link or not; the link works only for that address, and shows who it is for (partly hidden) to anyone else
- Invites last 14 days; inviting again updates the Role and renews it, keeping the link
- Personal Collection is never shared; Demo Collection has no Owner
- Role change or revoke takes effect on next query (permissions live in retrieval SQL)
- Pending invites: copy link again, cancel
- People with access: every Member sees the list (not for the Demo Collection, whose Members are every User); the Owner changes Roles, removes Members, and transfers ownership (the old Owner stays as an Editor); anyone else can leave; the Owner can't leave without transferring first

## Publish

- Owner toggles public (+ optional expiry: never, 1, 7, or 30 days; turning it on again starts afresh) → link + embed snippet
- The link is `/public/{collection id}`; the Personal Collection is never public
- The Demo Collection is always public: "Try the demo" on the sign-in page opens it at `/demo`; its questions count toward the same Visitor limits, so a busy demo can use up the day's cap for every Public Collection (accepted while traffic is small)
- Visitor asks anonymously, rate-limited per IP (20 questions an hour) and across all Visitors (200 a day), then told when to ask again; answers cite only that collection; each question stands alone (no follow-ups) and nothing is saved but the Answer Log entry
- The embed snippet is one script tag (`/widget.js` with the collection id); it adds a chat button that opens `/embed/{collection id}` in a frame, with the same rate limits as the link
- Off or expired: widget shows “unavailable”, API returns 404
- API Keys (collection settings › API keys, Owner only): name a key, copy its secret once (only a hash is kept), see when each was created and last used, revoke one at once; a key asks only its Collection, public or not; the Personal and Demo Collections have none; deleting the Collection deletes its keys
- `POST /ask` with `Authorization: Bearer <key>`: one JSON answer from the key's Collection, cited and verified as in the app; each question stands alone; 60 an hour per key and 200 a day across all keys (UTC day), then 429 with `Retry-After`; a missing, wrong, or revoked key gets 401; logged in the Answer Log with the key (channel `api`), not a User

## Improve

- Thumbs down + reason → saved with full trace in the Answer Log
- On the Demo Collection only, the maintainer promotes it to the Eval Set (question + expected passage); CI guards regressions
- Private Collections never feed the Eval Set; per-Collection eval sets for Owners are post-v1
- Nothing auto-trained; human in the loop
