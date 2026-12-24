import type { Recording } from "./api";
import { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { register, unregisterAll } from "@tauri-apps/plugin-global-shortcut";
import { api, type Source, type Status, type Note } from "./api";
import "@fontsource/chewy/latin.css";
import "./style.css";

const headline = "Too tired to type ... It's ok, just keep chirping it out";

function Typewriter() {
  const [length, setLength] = useState(0);
  const [replay, setReplay] = useState(0);
  useEffect(() => {
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    let timer: number;
    function type(position: number) {
      setLength(position);
      if (position === headline.length) {
        if (!motion.matches) timer = window.setTimeout(() => type(0), 2600);
      } else {
        timer = window.setTimeout(
          () => type(position + 1),
          position === 0
            ? 300
            : headline.slice(0, position).endsWith("...")
              ? 750
              : 85,
        );
      }
    }
    function start() {
      clearTimeout(timer);
      type(motion.matches ? headline.length : 0);
    }
    if (replay) type(0);
    else start();
    motion.addEventListener("change", start);
    return () => {
      clearTimeout(timer);
      motion.removeEventListener("change", start);
    };
  }, [replay]);
  return (
    <h1 aria-label={headline}>
      <button
        className="typewriter"
        aria-label="Replay typewriter animation"
        onClick={() => setReplay((count) => count + 1)}
      >
        {headline.slice(0, length)}
        <span className={length < headline.length ? "pending" : ""}>
          {headline.slice(length)}
        </span>
      </button>
    </h1>
  );
}

function Brand({ open, toggle }: { open: boolean; toggle: () => void }) {
  return (
    <header>
      <button
        className="brand"
        aria-label="Chirp menu"
        aria-expanded={open}
        onClick={toggle}
      >
        <svg viewBox="50 35 636 570" aria-hidden="true">
          <defs>
            <clipPath id="bird">
              <path d="M55 544Q53 521 72 505Q113 455 115 390L154 228Q180 122 230 95Q299 34 390 42Q527 50 540 91Q566 109 584 202L609 335L644 452Q653 478 676 515Q687 547 634 530Q580 515 534 476Q461 559 321 546Q242 544 198 506Q147 560 55 544" />
            </clipPath>
          </defs>
          <path
            d="M286 539L281 570L245 585M281 570L286 594M281 570L327 596M418 544L424 569L416 588M424 569L446 595M424 569L487 571"
            stroke="#00194e"
            strokeWidth="5"
            strokeLinecap="round"
            fill="none"
          />
          <image
            href="/chirp.png"
            width="750"
            height="635"
            clipPath="url(#bird)"
          />
        </svg>
        CHIRP
        <svg className="music" viewBox="0 0 60 70" aria-hidden="true">
          <g
            fill="none"
            stroke="currentColor"
            strokeWidth="2.3"
            strokeLinecap="round"
          >
            <path d="M25 40C9 31 33 21 23 8S14 26 23 43S12 58 14 50M28 39C38 28 14 22 15 37Q17 44 26 42M40 21l5-12 10 4-5 12M10 59L4 47l6 2M45 46V35l8-3v10M32 63V51l5 5" />
          </g>
          {[
            [38, 21],
            [48, 25],
            [8, 59],
            [42, 46],
            [50, 42],
            [29, 63],
          ].map(([x, y]) => (
            <ellipse
              key={x}
              cx={x}
              cy={y}
              rx="3.5"
              ry="2.8"
              fill="currentColor"
            />
          ))}
        </svg>
      </button>
      <div>Let chirp handle your chirping</div>
    </header>
  );
}
const defaults = {
  keys: ["Ctrl+Shift+Space", "Ctrl+Shift+R", "Ctrl+Shift+J"],
  enabled: true,
  tray: true,
  large: false,
};
const sources: Source[] = ["microphone", "system_audio"];
const pages = [
  "Home",
  "All transcripts",
  "Dictations",
  "System audio transcripts",
  "Settings",
];
const desktop = (args = {}) =>
  isTauri() ? invoke("desktop", args) : Promise.resolve();
function Indicator() {
  const [msg, set] = useState("");
  useEffect(() => {
    void listen<string>("notice", (e) => set(e.payload));
  }, []);
  return <aside>{msg}</aside>;
}
type Rename = (id: string, title: string) => void;
function TitleControl({
  note,
  renamed,
}: {
  note: Note | Recording;
  renamed: Rename;
}) {
  const [draft, edit] = useState(note.title),
    [error, fail] = useState(""),
    [saving, wait] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button
        className="pencil"
        aria-label={"Edit title for " + note.title}
        title="Edit title"
        onClick={() => {
          edit(note.title);
          fail("");
          dialog.current?.showModal();
        }}
      >
        <svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M2 17v5h5L19 10l-5-5zm13-13 5 5 2-2a2 2 0 0 0 0-3l-2-2a2 2 0 0 0-3 0z" />
        </svg>
      </button>
      <dialog
        ref={dialog}
        className="recording-card"
        aria-label="Edit note title"
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!draft.trim() || saving) return;
            wait(true);
            try {
              const result = await api.rename(note.id, draft.trim());
              renamed(result.id, result.title);
              dialog.current?.close();
            } catch {
              fail("Couldn’t save. Check the backend and vault file.");
            } finally {
              wait(false);
            }
          }}
        >
          <label>
            Edit title
            <input
              autoFocus
              required
              maxLength={200}
              value={draft}
              onChange={(e) => edit(e.target.value)}
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button
            type="button"
            disabled={saving}
            onClick={() => dialog.current?.close()}
          >
            Cancel
          </button>
          <button className="record" disabled={saving || !draft.trim()}>
            {saving ? "Saving…" : "Save"}
          </button>
        </form>{" "}
      </dialog>
    </>
  );
}
function Reader({
  note,
  back,
  renamed,
  drafts,
  saved,
}: {
  drafts: Map<string, string>;
  saved: (id: string, text: string) => void;
  renamed: Rename;
  note: Note;
  back: () => void;
}) {
  const [raw, set] = useState(false),
    [feedback, say] = useState("");
  const [draft, edit] = useState(
    () => drafts.get(note.id) ?? note.refined_text,
  );
  const [saving, wait] = useState(false);
  const dirty = draft !== note.refined_text;
  const content = raw ? note.raw_text : draft;
  async function save() {
    if (saving || !dirty || !draft.trim()) return;
    wait(true);
    say("");
    try {
      const result = await api.editTranscript(note.id, draft);
      if (drafts.get(note.id) === draft) drafts.delete(note.id);
      saved(result.id, result.refined_text);
      say("Saved to transcript history");
    } catch {
      say("Couldn’t save. Check the backend and the note’s Markdown file.");
    } finally {
      wait(false);
    }
  }
  const md =
    "# " +
    note.title +
    "\n\n" +
    note.created_at +
    "\n\n## Refined\n\n" +
    draft +
    "\n\n## Raw\n\n" +
    note.raw_text;
  return (
    <article
      className={
        content.length > 300 || /(?:[^\n]*\n){5}/.test(content)
          ? "note-editor expanded"
          : "note-editor"
      }
    >
      <div>
        {title(note)} <TitleControl note={note} renamed={renamed} />
      </div>
      <footer>
        <button onClick={back}>All notes ↓</button>
        <button
          onClick={() => {
            set(!raw);
            say("");
          }}
        >
          {raw ? "Raw" : "Refined"} ⇄
        </button>
        <button
          onClick={() =>
            navigator.clipboard.writeText(content).then(
              () => say("Copied!"),
              () => say("Copy failed"),
            )
          }
        >
          Copy
        </button>
        <a
          download={note.id + ".md"}
          href={"data:text/markdown;charset=utf-8," + encodeURIComponent(md)}
        >
          Export Markdown
        </a>
      </footer>
      <div className="note-body" data-text={content}>
        <textarea
          aria-label={raw ? "Original transcript" : "Edit note"}
          value={content}
          readOnly={raw || saving}
          onChange={(e) => {
            const value = e.target.value;
            edit(value);
            if (value === note.refined_text) drafts.delete(note.id);
            else drafts.set(note.id, value);
            say("");
          }}
          onKeyDown={(e) => {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
              e.preventDefault();
              if (!raw) void save();
            }
          }}
        />
      </div>
      <div className="note-actions">
        <small role="status">
          {feedback ||
            (raw
              ? "Original transcript · read only"
              : !draft.trim()
                ? "Enter some note text"
                : dirty
                  ? "Unsaved changes"
                  : "")}
        </small>
        {!raw && (
          <button
            className="record"
            disabled={saving || !dirty || !draft.trim()}
            onClick={save}
          >
            {saving ? "Saving…" : "Save"}
          </button>
        )}
      </div>
    </article>
  );
}
function title(n: Note | Recording) {
  return n.title + " – (" + new Date(n.created_at).toLocaleDateString() + ")";
}
function jump(id: string) {
  requestAnimationFrame(() => {
    const target = document.getElementById(id);
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({ block: "start" });
  });
}
function DateMenu({
  name,
  value,
  change,
}: {
  name: string;
  value: string;
  change: (date: string) => void;
}) {
  const [visible, show] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  function close() {
    show(false);
    button.current?.focus();
  }
  return (
    <div
      className="history-filter"
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
      }}
      onBlur={(e) => {
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget))
          show(false);
      }}
    >
      <button
        ref={button}
        className="hamburger"
        title={"Filter " + name + " by date"}
        aria-label={"Filter " + name + " by date"}
        aria-expanded={visible}
        onClick={() => show(!visible)}
      />
      {visible && (
        <div role="group" aria-label={name + " dates"}>
          <label>
            Find by date
            <input
              type="date"
              value={value}
              onChange={(e) => change(e.target.value)}
            />
          </label>
          <button
            onClick={() => {
              change("");
              close();
            }}
          >
            All dates
          </button>
          <button onClick={close}>Done</button>
        </div>
      )}
    </div>
  );
}
function DeleteItem({
  note,
  onDeleted,
}: {
  note: Note | Recording;
  onDeleted: (id: string) => void;
}) {
  const recording = "keyword" in note;
  const kind = recording ? "recording" : "transcript";
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  async function remove() {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      if (recording) await api.deleteRecording(note.id);
      else await api.deleteTranscript(note.id);
      dialog.current?.close();
      onDeleted(note.id);
    } catch {
      setBusy(false);
      setError(true);
    }
  }
  return (
    <>
      <button
        className="pencil trash"
        title={"Delete " + kind}
        aria-label={"Delete " + kind + " " + title(note)}
        onClick={() => {
          setError(false);
          dialog.current?.showModal();
        }}
      >
        <svg
          width="24"
          height="24"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7" />
        </svg>
      </button>
      <dialog
        className="recording-card delete-dialog"
        ref={dialog}
        aria-label={"Delete " + kind}
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        Delete {kind}?
        <p>
          “{title(note)}” and its {recording ? "WAV" : "Markdown"} file will be
          permanently deleted.
          {recording
            ? " Transcripts will stay."
            : " Saved recordings will stay."}
        </p>
        {error && (
          <div role="alert">
            Couldn’t delete this {kind}. Check the backend and vault file, then
            retry.
          </div>
        )}
        <button disabled={busy} onClick={() => dialog.current?.close()}>
          Cancel
        </button>
        <button className="record" disabled={busy} onClick={remove}>
          {busy ? "Deleting…" : "Delete"}
        </button>
      </dialog>
    </>
  );
}

function Library({
  showAll,
  generated,
  drafts,
  page,
  revision,
  menuButton,
}: {
  page: number;
  showAll: () => void;
  generated: number;
  drafts: Map<string, string>;
  revision: number;
  menuButton: React.ReactNode;
}) {
  const [q, search] = useState(""),
    [rows, update] = useState<Note[]>([]),
    [selected, open] = useState<Note>(),
    [audio, setAudio] = useState<Recording[]>([]),
    [playing, play] = useState(""),
    [date, setDate] = useState(""),
    [recorded, setRecorded] = useState(""),
    [keyword, find] = useState(""),
    [notesState, notesInfo] = useState("Loading…"),
    [audioState, audioInfo] = useState("Loading…"),
    [retry, reload] = useState(0),
    [playError, report] = useState(false),
    [boost, setBoost] = useState(true);
  // A fresh transcript should replace an older selection even under a history filter.
  const lastGenerated = useRef(generated);
  useEffect(() => {
    if (generated === lastGenerated.current) return;
    lastGenerated.current = generated;
    search("");
    open(undefined);
  }, [generated]);
  useEffect(() => {
    let live = true;
    const timer = setTimeout(() => {
      api.notes(q.trim()).then(
        (data) => {
          if (live) {
            update(data);
            notesInfo("");
          }
        },
        () => {
          if (live) notesInfo("Cannot load transcripts. Retry");
        },
      );
    }, 180);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [q, revision, retry]);
  useEffect(() => {
    let live = true;
    api.recordings().then(
      (data) => {
        if (live) {
          setAudio(data);
          audioInfo("");
        }
      },
      () => {
        if (live) audioInfo("Cannot load recordings. Retry");
      },
    );
    return () => {
      live = false;
    };
  }, [revision, retry]);
  const notes = rows.filter(
    (n) =>
      (page === 1 || n.source === sources[page - 2]) &&
      n.created_at.startsWith(date),
  );
  const recordings = audio.filter(
    (r) =>
      r.created_at.startsWith(recorded) &&
      (r.title + " " + r.keyword)
        .toLowerCase()
        .includes(keyword.trim().toLowerCase()),
  );
  const current = selected ?? rows[0];
  function saved(id: string, text: string) {
    const patch = (note: Note) =>
      note.id === id ? { ...note, refined_text: text } : note;
    update((list) => list.map(patch));
    open((note) => (note ? patch(note) : current && patch(current)));
    reload((x) => x + 1);
  }
  function deleted(id: string) {
    drafts.delete(id);
    update((list) => list.filter((n) => n.id !== id));
    open((note) => (note?.id === id ? undefined : note));
    reload((x) => x + 1);
  }
  const renamed: Rename = (id, title) => {
    function patch<T extends Note | Recording>(n: T) {
      return n.id === id ? { ...n, title } : n;
    }
    update((list) => list.map(patch));
    setAudio((list) => list.map(patch));
    open((n) => n && patch(n));
    reload((x) => x + 1);
  };
  function empty(state: string, message: string) {
    return state.includes("Retry") ? (
      <button className="card" onClick={() => reload((x) => x + 1)}>
        {state}
      </button>
    ) : (
      <div className="card">{state || message}</div>
    );
  }
  return (
    <>
      <div
        id="reader"
        tabIndex={-1}
        role="region"
        aria-label="Your notes"
        className="workspace"
      >
        {menuButton}
        {current ? (
          <Reader
            drafts={drafts}
            saved={saved}
            key={current.id}
            note={current}
            renamed={renamed}
            back={() => jump("library")}
          />
        ) : (
          <article>
            Your notes – ({new Date().toLocaleDateString()})
            <p>
              {notesState === "Loading…"
                ? notesState
                : "Record audio or select a saved note below."}
            </p>
          </article>
        )}
      </div>
      <div
        id="library"
        tabIndex={-1}
        role="region"
        aria-label={pages[page]}
        className="workspace"
      >
        <DateMenu name="transcripts" value={date} change={setDate} />
        <div className="history-label transcript-nav">
          <button
            onClick={() => {
              showAll();
              jump("reader");
            }}
          >
            ← Back to notes
          </button>
          {page !== 1 && <button onClick={showAll}>All transcripts</button>}
          <span>
            {page === 1 ? "Transcript history" : pages[page]} {date}
          </span>
        </div>
        <input
          type="search"
          aria-label="Search transcripts"
          placeholder="Search"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        {notesState || !notes.length
          ? empty(
              notesState,
              date || q ? "No matching transcripts" : "No transcripts yet",
            )
          : notes.map((n) => (
              <div className="card" key={n.id}>
                <button
                  className="open-note"
                  onClick={() => {
                    open(n);
                    jump("reader");
                  }}
                >
                  <span>{title(n)}</span>
                </button>
                <TitleControl note={n} renamed={renamed} />
                <DeleteItem note={n} onDeleted={deleted} />
                <small>
                  {n.source === "microphone" ? "Mic" : "System audio"}
                </small>
              </div>
            ))}
      </div>
      <div
        id="recordings"
        tabIndex={-1}
        role="region"
        aria-label="Saved recordings"
        className="workspace"
      >
        <DateMenu name="recordings" value={recorded} change={setRecorded} />
        <div className="history-label">Saved recordings {recorded}</div>
        <input
          type="search"
          aria-label="Search recordings by title or keyword"
          placeholder="Search"
          value={keyword}
          onChange={(e) => find(e.target.value)}
        />
        {audioState || !recordings.length
          ? empty(
              audioState,
              recorded || keyword
                ? "No matching recordings"
                : "No saved recordings yet",
            )
          : recordings.map((r) => (
              <div key={r.id}>
                <div className="card">
                  <button
                    className="open-note"
                    aria-expanded={playing === r.id}
                    onClick={() => {
                      report(false);
                      play(playing === r.id ? "" : r.id);
                    }}
                  >
                    <span>
                      {playing === r.id ? "▾ " : "▶ "}
                      {r.title}
                      {r.keyword ? " – (" + r.keyword + ")" : ""}
                    </span>
                  </button>
                  <TitleControl note={r} renamed={renamed} />
                  <DeleteItem
                    note={r}
                    onDeleted={(id) => {
                      setAudio((list) => list.filter((item) => item.id !== id));
                      play((previous) => (previous === id ? "" : previous));
                      reload((x) => x + 1);
                    }}
                  />
                  <small>{new Date(r.created_at).toLocaleDateString()}</small>
                </div>
                {playing === r.id && (
                  <>
                    <audio
                      key={String(boost)}
                      autoPlay
                      controls
                      aria-label={r.title}
                      src={
                        "http://127.0.0.1:8765/recordings/" +
                        r.id +
                        "/audio?boost=" +
                        boost
                      }
                      onError={() => report(true)}
                    />
                    <label className="boost-audio">
                      <input
                        type="checkbox"
                        checked={boost}
                        onChange={(e) => {
                          report(false);
                          setBoost(e.target.checked);
                        }}
                      />{" "}
                      Boost quiet recordings
                    </label>
                    {playError && (
                      <p role="alert">Couldn’t load this recording.</p>
                    )}
                  </>
                )}
              </div>
            ))}
      </div>
    </>
  );
}
function RecordingCard({
  warning,
  keyword,
  phase,
  dismiss,
  source,
  busy,
  failed,
  stop,
}: {
  keyword: string;
  warning?: boolean;
  phase: "starting" | "recording" | "offline" | "failed";
  dismiss: () => void;
  source: Source;
  busy: boolean;
  failed: boolean;
  stop: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const error = phase === "offline" || phase === "failed";
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className="recording-card"
      aria-labelledby="recording-title"
      aria-describedby="recording-source"
      onCancel={(event) => (error ? dismiss() : event.preventDefault())}
    >
      <div id="recording-source">
        {phase === "recording" && (
          <span className="live-dot" aria-hidden="true" />
        )}
        {source === "microphone" ? "Microphone" : "System audio"}
      </div>
      <h2 id="recording-title" aria-live="polite">
        {
          {
            starting: "Starting recording…",
            recording: "Recording in progress",
            offline: "Can’t reach Chirp",
            failed: "Couldn’t start recording",
          }[phase]
        }
      </h2>
      {error ? (
        <>
          <div role="alert">
            {phase === "offline"
              ? "Check that the local backend is running on port 8765."
              : "Check your audio device and try again."}
          </div>
          <button className="record" onClick={dismiss}>
            Close
          </button>
        </>
      ) : (
        phase === "recording" && (
          <>
            {warning ? (
              <div role="alert">
                Speech recognition unavailable. Use Stop to save.
              </div>
            ) : (
              keyword && <p>Say “{keyword}” to stop and save.</p>
            )}
            {failed && (
              <div role="alert">Couldn’t stop recording. Try again.</div>
            )}
            <button className="record" disabled={busy} onClick={stop}>
              <span aria-hidden="true">■ </span>
              {busy ? "Stopping…" : "Stop"}
            </button>
          </>
        )
      )}
    </dialog>
  );
}
function App() {
  const [generated, markGenerated] = useState(0);
  const drafts = useRef(new Map<string, string>());
  const [keyword, setKeyword] = useState("");
  const options = useRef<HTMLDialogElement>(null);
  const [attempt, setAttempt] = useState<Source>();
  const [prefs, save] = useState<typeof defaults>(
    () => JSON.parse(localStorage.chirp || "null") || defaults,
  );
  const [page, go] = useState(0),
    [menu, show] = useState(false),
    [revision, refresh] = useState(0);
  const [status, set] = useState<Status>(),
    [notice, say] = useState(""),
    [warn, warning] = useState(""),
    [busy, wait] = useState(false);
  const lock = useRef(false),
    previous = useRef<Status | undefined>(undefined),
    sequence = useRef(0);
  async function poll() {
    const id = ++sequence.current;
    try {
      const s = await api.status();
      if (id !== sequence.current) return;
      const before = previous.current;
      if (!previous.current) refresh((x) => x + 1);
      previous.current = s;
      set(s);
      if (s.state !== "idle") setAttempt(undefined);
      if (before && before.state !== "idle" && s.state === "idle") {
        if (!s.error && s.result && s.mode !== "recording") {
          markGenerated((count) => count + 1);
        }
        refresh((x) => x + 1);
        say(
          s.error || !s.result
            ? "Recording failed."
            : s.mode === "recording"
              ? "Recording saved!"
              : s.source === "microphone"
                ? "Copied to clipboard!"
                : "Transcript saved!",
        );
      }
    } catch {
      if (id === sequence.current) set(undefined);
    }
  }
  useEffect(() => {
    void poll();
    const t = setInterval(() => {
      if (!lock.current) void poll();
    }, 900);
    return () => clearInterval(t);
  }, []);
  async function toggle(
    source: Source,
    action: "start" | "stop" | "toggle" | "save" = "toggle",
  ) {
    if (lock.current) return;
    lock.current = true;
    setAttempt(action === "start" || action === "save" ? source : undefined);
    wait(true);
    say("");
    sequence.current++;
    try {
      const s = await api.status();
      if (s.state === "idle" && action !== "stop") {
        if (action === "save") await api.saveAudio(keyword);
        else await api.start(source);
        previous.current = { ...s, state: "recording", source };
      } else if (
        s.state === "recording" &&
        s.source === source &&
        (action === "stop" || (action === "toggle" && s.mode !== "recording"))
      ) {
        previous.current = s;
        await api.stop();
      }
    } catch {
      say("Recording failed.");
    } finally {
      await poll();
      lock.current = false;
      wait(false);
    }
  }
  const active = status?.state === "recording";

  const message = !status
    ? "Connect to the Chirp backend"
    : active
      ? status.source === "microphone"
        ? "Listening..."
        : "Recording system audio..."
      : status.state === "processing"
        ? "Processing..."
        : notice || (status.error ? "Recording failed." : "");
  useEffect(() => {
    void desktop({ message: status ? message : "" });
  }, [message, !!status]);
  useEffect(() => {
    const t = setTimeout(() => say(""), 3500);
    return () => clearTimeout(t);
  }, [notice]);
  useEffect(() => {
    localStorage.chirp = JSON.stringify(prefs);
    void desktop({ hide: prefs.tray });
  }, [prefs]);
  useEffect(() => {
    if (!isTauri()) return;
    let live = true;
    async function bind() {
      await unregisterAll();
      warning("");
      if (prefs.enabled)
        for (const [i, key] of prefs.keys.entries()) {
          if (!live) return;
          if (!key.includes("+") || /enter|return/i.test(key)) throw Error();
          await register(key, (e) => {
            if (live && e.state === "Pressed") {
              if (i === 2) void desktop();
              else void toggle(sources[i]);
            }
          });
        }
    }
    bind().catch(() => warning("Shortcut unavailable. Check Settings."));
    return () => {
      live = false;
    };
  }, [prefs.keys, prefs.enabled]);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") show(false);
      if (
        page !== 4 &&
        window.scrollY < 100 &&
        !menu &&
        e.key === "Enter" &&
        !e.repeat &&
        e.target === document.body
      )
        void toggle("system_audio");
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [page, menu]);
  return (
    <div className={prefs.large ? "large" : ""}>
      <Brand open={menu} toggle={() => show(!menu)} />
      {menu && (
        <nav>
          {pages.map((label, i) => (
            <button
              key={label}
              onClick={() => {
                go(i);
                jump(i === 4 ? "settings" : i === 0 ? "home" : "library");
                show(false);
              }}
            >
              {label}
            </button>
          ))}
        </nav>
      )}
      {active && status.source ? (
        <RecordingCard
          keyword={status?.keyword ?? ""}
          warning={status?.keyword_warning}
          phase="recording"
          dismiss={() => setAttempt(undefined)}
          source={status.source}
          busy={busy}
          failed={notice === "Recording failed."}
          stop={() => void toggle(status.source!, "stop")}
        />
      ) : attempt ? (
        <RecordingCard
          keyword={status?.keyword ?? ""}
          warning={status?.keyword_warning}
          source={attempt}
          phase={busy ? "starting" : status ? "failed" : "offline"}
          dismiss={() => setAttempt(undefined)}
          busy={busy}
          failed={false}
          stop={() => void toggle(attempt, "stop")}
        />
      ) : (
        <output>{message || warn}</output>
      )}
      {page !== 4 ? (
        <>
          <main id="home" tabIndex={-1}>
            <Typewriter />
            <section>
              {sources.map((s, i) => {
                const label = i
                  ? "Start recording system audio"
                  : "Start microphone";
                const stopping =
                  active && status.source === s && status.mode !== "recording";
                const hint = i
                  ? "For system audio detection press Enter"
                  : "For dictation, press " + prefs.keys[0];
                return (
                  <div key={s}>
                    <div className="hint">
                      {i || prefs.enabled ? hint : "For dictation"}
                      <br />
                      (or)
                    </div>
                    <button
                      aria-label={stopping ? "Stop recording" : label}
                      className="record"
                      aria-pressed={stopping}
                      disabled={
                        busy ||
                        status?.state === "processing" ||
                        (active && !stopping)
                      }
                      onClick={() => toggle(s, stopping ? "stop" : "start")}
                    >
                      {stopping ? "Stop recording" : label}
                    </button>
                  </div>
                );
              })}
              <div>
                <div className="hint">
                  Save microphone audio
                  <br />
                  {keyword
                    ? "Stop on “" + keyword + "”"
                    : "Optional stop keyword"}
                </div>
                <div className="save-audio">
                  <button
                    className="record"
                    disabled={busy || active || status?.state === "processing"}
                    onClick={() => toggle("microphone", "save")}
                  >
                    Start and save recording
                  </button>
                  <button
                    className="dots"
                    title="Set stop keyword"
                    aria-label="Set stop keyword"
                    onClick={() => options.current?.showModal()}
                  >
                    ⋮
                  </button>
                </div>
              </div>
            </section>
            <dialog
              ref={options}
              className="recording-card"
              aria-label="Recording options"
            >
              <form
                key={keyword}
                onSubmit={(e) => {
                  e.preventDefault();
                  setKeyword(
                    String(new FormData(e.currentTarget).get("phrase") ?? "")
                      .trim()
                      .replace(/\s+/g, " "),
                  );
                  options.current?.close();
                }}
              >
                <label>
                  Stop keyword (optional)
                  <input
                    name="phrase"
                    autoFocus
                    maxLength={80}
                    defaultValue={keyword}
                    placeholder="e.g. finish recording"
                  />
                </label>
                <p>
                  Say this word or phrase to stop and save the recording. Leave
                  it blank to stop manually.
                </p>
                <button
                  type="button"
                  onClick={() => {
                    options.current?.close();
                    options.current?.querySelector("form")?.reset();
                  }}
                >
                  Cancel
                </button>
                <button className="record">Apply</button>
              </form>
            </dialog>
            <button
              className="down"
              aria-label="Scroll to your notes"
              onClick={() => jump("reader")}
            >
              ⌄
            </button>
          </main>
          <Library
            showAll={() => go(1)}
            generated={generated}
            drafts={drafts.current}
            page={page || 1}

            revision={revision}
            menuButton={
              <button
                className="hamburger"
                aria-label="Menu"
                onClick={() => show(!menu)}
              />
            }
          />
        </>
      ) : (
        <div className="workspace" id="settings" tabIndex={-1}>
          <button
            className="hamburger"
            aria-label="Menu"
            onClick={() => show(!menu)}
          />

          <article>
            Settings
            {(["enabled", "tray", "large"] as const).map((k, i) => (
              <label key={k}>
                <input
                  type="checkbox"
                  checked={prefs[k]}
                  onChange={() => save({ ...prefs, [k]: !prefs[k] })}
                />
                {
                  [
                    "Global shortcuts",
                    "Close to tray",
                    "Large transcript text",
                  ][i]
                }
              </label>
            ))}
            {prefs.keys.map((key, i) => (
              <label key={i}>
                {["Microphone", "System audio", "Open Chirp"][i]}{" "}
                <input
                  defaultValue={key}
                  onBlur={(e) =>
                    save({
                      ...prefs,
                      keys: prefs.keys.map((v, j) =>
                        i === j ? e.target.value.trim() : v,
                      ),
                    })
                  }
                />
              </label>
            ))}
            <small>{warn}</small>
          </article>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  location.search === "?indicator" ? <Indicator /> : <App />,
);
