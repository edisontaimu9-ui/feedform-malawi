import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError } from "../../api/client";
import { assistantApi } from "../../api/endpoints";
import { TextField } from "../../components/Field";
import { FormError } from "../../components/FormError";
import { useApi } from "../../hooks/useApi";
import type { AssistantAnswer, AssistantTurn } from "../../types/api";

export const SUGGESTED_QUESTIONS = [
  "How do I add an ingredient?",
  "How do I change a price?",
  "How do I run the optimiser?",
  "What if no mix exists?",
];

// The limits the API accepts for history.
const HISTORY_TURNS = 6;
const TURN_CHARS = 1500;

const DOCUMENTS: Record<string, string> = {
  "USER_GUIDE.md": "User guide",
  "FORMULATION_METHODOLOGY.md": "Formulation methodology",
};

interface Exchange {
  question: string;
  reply: AssistantAnswer;
}

/** Earlier exchanges that were answered, newest last, within what the API accepts. */
export function historyFrom(exchanges: Exchange[]): AssistantTurn[] {
  return exchanges
    .filter((e) => e.reply.status === "answered")
    .flatMap((e): AssistantTurn[] => [
      { role: "user", content: e.question },
      { role: "assistant", content: e.reply.answer.slice(0, TURN_CHARS) },
    ])
    .slice(-HISTORY_TURNS);
}

function Reply({ reply }: { reply: AssistantAnswer }) {
  return (
    <>
      <p className="chat-answer">{reply.answer}</p>
      {reply.unverified_numbers.length > 0 && (
        <p className="notice">
          Check these figures before using them. They are not in the sources:{" "}
          {reply.unverified_numbers.join(", ")}
        </p>
      )}
      {reply.sources.length > 0 && (
        <div className="muted chat-sources">
          Sources
          <ul>
            {reply.sources.map((s) => (
              <li key={`${s.document}|${s.heading}`}>
                {DOCUMENTS[s.document] ?? s.document}: {s.heading}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

export function AssistantPage() {
  const health = useApi(() => assistantApi.health(), []);
  // Kept in this screen only: nothing is stored, and leaving the page clears it.
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const latest = useRef<HTMLLIElement>(null);

  const status = health.data?.status;
  const off = status === "disabled";

  useEffect(() => {
    latest.current?.scrollIntoView?.({ block: "nearest" });
  }, [exchanges.length, pending]);

  async function ask(text: string) {
    const asked = text.trim();
    if (!asked || pending !== null || off) return;
    setPending(asked);
    setError(null);
    setQuestion("");
    try {
      const reply = await assistantApi.ask(asked, historyFrom(exchanges));
      setExchanges((all) => [...all, { question: asked, reply }]);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", "Something went wrong."));
      setQuestion(asked); // so it can be sent again without retyping
    } finally {
      setPending(null);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void ask(question);
  }

  return (
    <>
      <h1>Ask FeedForm</h1>
      <p className="muted">
        Questions about how to use the app. It cannot see or change your data, and it can be wrong:
        check the sources.
      </p>
      {off && <p className="notice">Ask FeedForm is switched off on this server.</p>}
      {status !== undefined && status !== "ok" && !off && (
        <p className="notice">Ask FeedForm may not be available right now.</p>
      )}

      <ul className="plain-list" aria-live="polite">
        {exchanges.map((e, i) => (
          <li key={i} ref={i === exchanges.length - 1 && pending === null ? latest : undefined}>
            <h2>{e.question}</h2>
            <Reply reply={e.reply} />
          </li>
        ))}
        {pending !== null && (
          <li ref={latest}>
            <h2>{pending}</h2>
            <p className="muted">Thinking…</p>
          </li>
        )}
      </ul>

      <FormError error={error} />

      {exchanges.length === 0 && pending === null && (
        <div className="row" role="group" aria-label="Suggested questions">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button key={q} type="button" className="btn" disabled={off} onClick={() => void ask(q)}>
              {q}
            </button>
          ))}
        </div>
      )}

      <form className="card form" onSubmit={submit}>
        <TextField label="Your question" maxLength={500} value={question} onChange={setQuestion} />
        <div className="row">
          <button type="submit" className="btn btn-primary" disabled={off || pending !== null || !question.trim()}>
            Ask
          </button>
          {exchanges.length > 0 && (
            <button type="button" className="btn" disabled={pending !== null} onClick={() => setExchanges([])}>
              Clear conversation
            </button>
          )}
        </div>
      </form>
    </>
  );
}
