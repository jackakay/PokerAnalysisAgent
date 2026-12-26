"use client";

import { useEffect, useRef, useState } from "react";
import { getReply, type Message } from "@/lib/chat";

const SUGGESTIONS = [
  "Why do I lose so much from the big blind?",
  "Do I fold too often to 3-bets?",
  "Do I play worse late at night?",
];

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [failed, setFailed] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (messages.length > 0) endRef.current?.scrollIntoView({ block: "end" });
  }, [messages, waiting, failed]);

  async function requestReply(history: Message[]) {
    setWaiting(true);
    setFailed(false);
    try {
      const text = await getReply(history);
      setMessages([...history, { id: crypto.randomUUID(), role: "assistant", text }]);
    } catch {
      setFailed(true);
    } finally {
      setWaiting(false);
    }
  }

  function send(text: string) {
    const trimmed = text.trim();
    if (!trimmed || waiting) return;
    const history: Message[] = [
      ...messages,
      { id: crypto.randomUUID(), role: "user", text: trimmed },
    ];
    setMessages(history);
    setDraft("");
    inputRef.current?.focus();
    void requestReply(history);
  }

  const empty = messages.length === 0;

  return (
    <div className="relative flex min-h-0 flex-1 flex-col overflow-y-auto [scrollbar-color:var(--color-regal-navy)_transparent]">
      <div className="flex flex-1 shrink-0 flex-col">
        {empty ? (
          <div className="mx-auto mt-auto w-full max-w-3xl px-4 pt-10 pb-6 sm:px-6">
            <h1 className="max-w-lg text-4xl leading-tight font-semibold tracking-tight text-balance sm:text-5xl">
              What do you want to know about your game?
            </h1>
            <ul className="mt-8 divide-y divide-regal-navy border-y border-regal-navy">
              {SUGGESTIONS.map((question) => (
                <li key={question}>
                  <button
                    type="button"
                    onClick={() => send(question)}
                    className="w-full py-3.5 text-left text-mist-dim transition-colors hover:text-mist"
                  >
                    {question}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
            <h1 className="sr-only">Chat</h1>
            <div role="log" aria-label="Conversation" className="flex flex-col gap-7">
              {messages.map((message) =>
                message.role === "user" ? (
                  <p
                    key={message.id}
                    className="max-w-[85%] self-end rounded-xl bg-regal-navy px-4 py-2.5 wrap-anywhere whitespace-pre-wrap"
                  >
                    <span className="sr-only">You: </span>
                    {message.text}
                  </p>
                ) : (
                  <p
                    key={message.id}
                    className="max-w-[65ch] leading-relaxed wrap-anywhere whitespace-pre-wrap"
                  >
                    <span className="sr-only">Reply: </span>
                    {message.text}
                  </p>
                ),
              )}
              {waiting && (
                <p className="text-mist-dim motion-safe:animate-pulse">Thinking…</p>
              )}
              {failed && (
                <p>
                  The reply didn&apos;t come through.{" "}
                  <button
                    type="button"
                    onClick={() => void requestReply(messages)}
                    className="underline underline-offset-4"
                  >
                    Try again
                  </button>
                </p>
              )}
            </div>
          </div>
        )}
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          send(draft);
        }}
        className="sticky bottom-0 mx-auto w-full max-w-3xl shrink-0 bg-ink-black px-4 pt-2 pb-4 sm:px-6 sm:pb-8"
      >
        <div className="flex items-end gap-2 rounded-2xl border border-regal-navy bg-prussian-blue p-2 focus-within:border-school-bus-yellow">
          <textarea
            ref={inputRef}
            rows={1}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                send(draft);
              }
            }}
            aria-label="Your question"
            placeholder="Ask about your hands"
            className="field-sizing-content max-h-48 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 outline-none placeholder:text-mist-dim"
          />
          <button
            type="submit"
            disabled={!draft.trim() || waiting}
            className="h-11 shrink-0 rounded-xl bg-school-bus-yellow px-5 font-semibold text-ink-black transition-colors hover:bg-gold disabled:bg-regal-navy disabled:text-mist-dim"
          >
            Send
          </button>
        </div>
      </form>
      <div ref={endRef} />
    </div>
  );
}
