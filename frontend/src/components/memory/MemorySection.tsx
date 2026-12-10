// MemorySection.tsx — "What AIm remembers": every fact the Memory Keeper saved (or you added), each
// with Edit and Forget. Health details are only kept when you ask AIm to remember them.
// Called by: pages/SettingsPage.tsx (the "You" page).  Calls: hooks/useFacts.ts.
// Tested in: components/memory/MemorySection.test.tsx, by hand at 390 / 1280 px.
import { useState, type FormEvent } from "react";
import { useFactChanges, useFacts } from "../../hooks/useFacts";
import type { UserFact } from "../../types/api";

const field = "min-h-11 w-full rounded-xl border border-border bg-surface px-3";
const button = "min-h-11 rounded-xl border border-border px-3 text-sm font-medium";

const label = (key: string) => key.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

function FactRow({ fact }: { fact: UserFact }) {
  const { update, remove } = useFactChanges();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(fact.value);

  const save = (event: FormEvent) => {
    event.preventDefault();
    if (!value.trim()) return;
    update.mutate({ id: fact.id, value: value.trim() }, { onSuccess: () => setEditing(false) });
  };

  return (
    <li className="flex flex-col gap-2 border-t border-border py-3 first:border-t-0 sm:flex-row sm:items-center sm:justify-between">
      {editing ? (
        <form onSubmit={save} className="flex w-full flex-col gap-2 sm:flex-row sm:items-center">
          <label className="flex-1">
            <span className="sr-only">{label(fact.key)}</span>
            <input
              value={value}
              onChange={(e) => setValue(e.target.value)}
              onKeyDown={(e) => e.key === "Escape" && setEditing(false)}
              maxLength={300}
              autoFocus
              className={field}
            />
          </label>
          <div className="flex gap-2">
            <button type="submit" disabled={update.isPending} className={`${button} bg-accent text-white`}>
              Save
            </button>
            <button type="button" onClick={() => setEditing(false)} className={button}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <span>
            <span className="block text-xs text-muted">{label(fact.key)}</span>
            <span className="font-medium">{fact.value}</span>
            {fact.source === "chat" && <span className="ml-2 text-xs text-muted">picked up from a chat</span>}
          </span>
          <span className="flex gap-2">
            <button type="button" onClick={() => setEditing(true)} className={button}>
              Edit
            </button>
            <button
              type="button"
              onClick={() => remove.mutate(fact.id)}
              disabled={remove.isPending}
              className={button}
              aria-label={`Forget ${label(fact.key)}`}
            >
              Forget
            </button>
          </span>
        </>
      )}
    </li>
  );
}

export function MemorySection() {
  const facts = useFacts();
  const { add } = useFactChanges();
  const [key, setKey] = useState("");
  const [value, setValue] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!key.trim() || !value.trim()) return;
    add.mutate(
      { key: key.trim(), value: value.trim(), category: "other" },
      { onSuccess: () => (setKey(""), setValue("")) },
    );
  };

  return (
    <section aria-labelledby="memory-title" className="flex flex-col gap-3 rounded-2xl border border-border bg-surface p-4">
      <header>
        <h2 id="memory-title" className="font-semibold">
          What AIm remembers
        </h2>
        <p className="text-sm text-muted">
          AIm uses these so it doesn't ask twice. Edit or forget any of them. Health details are only saved
          when you ask AIm to remember them.
        </p>
      </header>

      {facts.isLoading && <p className="text-sm text-muted">Loading…</p>}
      {facts.error && <p className="rounded-xl bg-care px-3 py-2 text-sm text-care-ink">{facts.error.message}</p>}
      {facts.data && facts.data.length === 0 && (
        <p className="text-sm text-muted">Nothing yet. Tell AIm things like "I live in Pune" in a chat.</p>
      )}
      {facts.data && facts.data.length > 0 && (
        <ul>
          {facts.data.map((fact) => (
            <FactRow key={fact.id} fact={fact} />
          ))}
        </ul>
      )}

      <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row">
        <label className="flex-1">
          <span className="sr-only">What</span>
          <input value={key} onChange={(e) => setKey(e.target.value)} placeholder="e.g. Home city" maxLength={40} className={field} />
        </label>
        <label className="flex-1">
          <span className="sr-only">Value</span>
          <input value={value} onChange={(e) => setValue(e.target.value)} placeholder="e.g. Pune" maxLength={300} className={field} />
        </label>
        <button type="submit" disabled={add.isPending} className={`${button} bg-accent text-white`}>
          Add
        </button>
      </form>
      {add.error && <p className="text-sm text-care-ink">{add.error.message}</p>}
    </section>
  );
}
