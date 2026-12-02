import type { Metadata } from "next";
import Link from "next/link";

import { Wordmark } from "@/components/wordmark";

export const metadata: Metadata = { title: "Privacy · Docent" };

export default function PrivacyPage() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-col gap-8 px-4 py-12">
      <Link href="/" aria-label="Docent home" className="self-start">
        <Wordmark />
      </Link>
      <article className="flex flex-col gap-4 px-2 [&_h2]:mt-4 [&_h2]:font-serif [&_h2]:text-heading [&_ul]:flex [&_ul]:list-disc [&_ul]:flex-col [&_ul]:gap-2 [&_ul]:pl-5">
        <h1 className="font-serif text-question font-medium">Privacy notice</h1>
        <p className="text-muted-foreground">
          Docent is a personal portfolio project, not a commercial service. This notice says
          what it stores and why, in plain words. Last updated 21 November 2026 (v0.1).
        </p>
        <h2>What Docent stores</h2>
        <ul>
          <li>
            <strong>Your sign-in details:</strong> your email address and an ID for you. If you
            sign in with Google, your name and profile picture from Google are also kept by the
            sign-in service. Docent gets no other access to your Google data.
          </li>
          <li>
            <strong>Sign-in records:</strong> the sign-in service (Supabase) logs sign-in
            activity, including network addresses, to protect accounts from abuse.
          </li>
          <li>
            <strong>Your Collections:</strong> their names and who is a Member of each.
          </li>
          <li>
            <strong>Your documents:</strong> each file you upload, and the text and search data
            Docent makes from it, so it can answer and show its sources. Deleting a document
            removes the file, its text, and its search data; passages that earlier answers
            cited stay with those answers, and in the answer log for up to 90 days. When you
            replace a document, the passages earlier answers cited are kept too.
          </li>
          <li>
            <strong>Your conversations:</strong> each question you ask and its answer, with the
            passages it cited, so you can reopen a conversation and check its sources. They are
            kept until you delete them, which you can do from each conversation.
          </li>
          <li>
            <strong>An answer log:</strong> for each answer, the question, which passages were
            found, the prompt sent to the AI model, the reply, timings, and any rating you give it
            (with your reason and note, if you add them), to measure and
            improve answer quality. Entries are deleted after 90 days, and are kept for those
            90 days even if you delete the conversation or your account.
          </li>
          <li>
            <strong>Questions asked of a public collection:</strong> anyone with a public
            collection&rsquo;s link, or on a website showing its chat button, can ask it without
            signing in. The chat button sets no cookies on that website. Their questions and answers go
            to the answer log, not linked to anyone, and are deleted after 90 days.
          </li>
          <li>
            <strong>Questions asked with an API key:</strong> a collection&rsquo;s owner can
            create keys that let their own apps ask it. Those questions and answers go to the
            answer log with the key that asked, and are deleted after 90 days. The key itself is
            kept only in a form that can&rsquo;t be turned back into it.
          </li>
          <li>
            <strong>Counts for rate limits:</strong> to limit how often people can ask public
            collections, Docent counts each visitor&rsquo;s questions under a one-way, keyed
            hash of their network address, never the address itself. Counts more than two days
            old are deleted when the next question arrives.
          </li>
        </ul>
        <h2>Who processes it</h2>
        <p>
          Data is stored with Supabase and the app runs on Vercel, both in Singapore. When you
          upload a document, its text is sent to Google (Gemini) to build search data, and so
          is each question you ask. To answer, Docent sends your question, the passages it
          found and, for follow-ups, your recent questions and answers in that conversation to
          Groq, or to Google if Groq is unavailable. Their free tiers may use what they
          receive to improve their products, so{" "}
          <strong>don&rsquo;t upload confidential or personal documents.</strong>
        </p>
        <h2>Deleting your data</h2>
        <p>
          Self-service deletion isn&rsquo;t available yet. Until it is, ask through the link below
          and everything stored about you will be removed.
        </p>

        <h2>Questions</h2>
        <p>
          Open an issue on the project&rsquo;s{" "}
          <a
            href="https://github.com/babarshahzad2005/docent/issues"
            className="underline underline-offset-2"
          >
            GitHub repository
          </a>
          .
        </p>
      </article>
    </main>
  );
}
