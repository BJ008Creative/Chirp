import { modelName, liveStage } from "./modelStatus";
import { useState, useEffect } from "react";
import { invoke } from "@tauri-apps/api/core";
import Markdown from "react-markdown";
export function ai<T>(action: string, body: unknown = null) {
  return invoke<T>("api", { path: "/ai/" + action, query: "", body });
}
export type Progress = {
  stage: string;
  notice: string;
  error: string;
  raw: string;
  text: string;
  done: boolean;
  models: Record<string, string>;
  segments: { start: number; end: number; text: string }[];
  drafts: string[];
};
export function pollJob(key: string, cancel = false) {
  return ai<Progress>("poll", { key, cancel });
}
export function ProgressView({
  job,
  cancel,
  magic = false,
}: {
  job: Progress;
  cancel: () => void;
  magic?: boolean;
}) {
  return (
    <div className="ai-progress">
      <small role="status">
        {job.error ? "Stopped · " + job.error : liveStage(job.stage)}
      </small>
      {!job.done && <button onClick={cancel}>Cancel</button>}
      {job.raw && (
        <details open={!job.text}>
          <summary>Raw text · {job.segments.length} segments</summary>
          <p>{job.raw}</p>
          {!!job.segments.length && (
            <details>
              <summary>Source timing</summary>
              {job.segments.map((part, i) => (
                <p key={i}>
                  {part.start.toFixed(1)}s – {part.end.toFixed(1)}s ·{" "}
                  {part.text}
                </p>
              ))}
            </details>
          )}
        </details>
      )}
      {job.text && (
        <>
          <small>{job.done ? "Partial draft" : "Generating…"}</small>
          {magic ? (
            <div className="magic-preview">
              <Markdown
                skipHtml
                disallowedElements={["a", "img"]}
                unwrapDisallowed
              >
                {job.text}
              </Markdown>
            </div>
          ) : (
            <p>{job.text}</p>
          )}
        </>
      )}
      {job.drafts.map((d, i) => (
        <details key={i}>
          <summary>Interrupted draft</summary>
          <p>{d}</p>
        </details>
      ))}
    </div>
  );
}
type Choice = {
  provider: string;
  groq_model: string;
  local_model: string;
  allow_local_fallback: boolean;
};
type Op = "transcription" | "refinement" | "magify";
type Pref = Record<Op, Choice> & {
  language: string;
  threads: number;
  beam: number;
  context: number;
  format: string;
  mode: string;
  refine_prompt: string;
  notes_prompt: string;
  references: boolean;
};
type Inventory = {
  settings: Pref;
  error: string;
  ollama: {
    installed: boolean;
    running: boolean;
    models: Record<string, { size: number }>;
  };
  speech: Record<string, { ready: boolean; size: number; mb: number }>;
  whisper: boolean;
  free: number;
  tests: Record<string, number>;
  suggested: Record<string, number>;
  voice: string[];
  text: string[];
  key: boolean;
};
const ops: Op[] = ["transcription", "refinement", "magify"];
const names = [
  "🎙 Voice Transcription",
  "Text Refinement",
  "🪄 Magify · Magic Notes",
];
function selection(p: Pref, op: Op) {
  if (op === "refinement" && ["Off", "Verbatim"].includes(p.mode))
    return p.mode + " · No model";
  const c = p[op];
  if (c.provider === "groq") return "Groq · " + modelName(c.groq_model);
  if (op === "transcription")
    return (
      "Local · " +
      modelName("whisper-" + c.local_model).replace(
        /^whisper-(.)/,
        (_, letter) => "Whisper " + letter.toUpperCase(),
      )
    );
  return "Ollama · " + c.local_model;
}
export function Models() {
  const [data, set] = useState<Inventory>(),
    [prefs, edit] = useState<Pref>(),
    [manage, show] = useState(false),
    [saving, setSaving] = useState(false),
    [msg, say] = useState(""),
    [key, track] = useState(""),
    [confirm, ask] = useState("");
  async function refresh() {
    try {
      const result = await ai<Inventory>("models");
      set(result);
      edit((p) => p ?? result.settings);
      if (result.error) say(result.error);
    } catch {
      say("Couldn’t load runtimes. Check Chirp and refresh.");
    }
  }
  useEffect(() => {
    void refresh();
  }, []);
  useEffect(() => {
    if (!key) return;
    let live = true;
    async function check() {
      try {
        const j = await pollJob(key);
        if (!live) return;
        say(j.error || j.notice || j.stage);
        if (j.done) {
          track("");
          void refresh();
        } else setTimeout(check, 450);
      } catch {
        if (live) {
          track("");
          say("Connection lost. Refresh to check installed models.");
        }
      }
    }
    void check();
    return () => {
      live = false;
    };
  }, [key]);
  if (!prefs || !data)
    return <button onClick={refresh}>{msg || "Checking local models…"}</button>;
  const p = prefs,
    d = data;
  const dirty = JSON.stringify(p) !== JSON.stringify(d.settings);
  const installed = Object.keys(d.ollama.models);
  const whisper = Object.keys(d.speech);
  function change(op: Op, fields: Partial<Choice>) {
    edit({ ...p, [op]: { ...p[op], ...fields } });
  }
  async function action(kind: string, name: string, action: string) {
    const id = kind + name + action;
    if (action !== "test" && confirm !== id) {
      ask(id);
      return;
    }
    ask("");
    say("Starting…");
    try {
      track(
        (
          await ai<{ key: string }>("start", {
            kind,
            name,
            action,
            confirmed: true,
          })
        ).key,
      );
    } catch {
      say("Could not start. Finish the current model task and retry.");
    }
  }
  function buttons(speech: boolean, name: string) {
    const kind = speech ? "speech" : "llm",
      id = kind + name;
    const ready = speech ? d.speech[name]?.ready : installed.includes(name);
    const runtime = speech ? d.whisper : d.ollama.running;
    const size = speech ? d.speech[name]?.size : d.ollama.models[name]?.size;
    const mb = speech ? d.speech[name]?.mb : d.suggested[name];
    return (
      <div className="model-actions">
        <small>
          {!runtime ? "Runtime unavailable" : ready ? "Installed" : "Missing"}{" "}
          {ready ? Math.round(size / 1e6) + " MB" : mb ? "~" + mb + " MB" : ""}{" "}
          {d.tests[name] != null ? " · test " + d.tests[name] + "s" : ""}
        </small>
        {(ready ? ["test", "remove"] : ["download"]).map((a) => (
          <span key={a}>
            {confirm === id + a && (
              <strong>
                {a === "remove"
                  ? speech
                    ? "Delete these weights?"
                    : "Other apps may use this Ollama model. Remove it?"
                  : "Download " + name + "?"}
                <button onClick={() => ask("")}>Cancel</button>
              </strong>
            )}
            <button
              disabled={!!key || !runtime || (!ready && !mb)}
              onClick={() => action(kind, name, a)}
            >
              {confirm === id + a ? "Confirm " : ""}
              {a}
            </button>
          </span>
        ))}
      </div>
    );
  }
  function section(op: Op, i: number) {
    const c = p[op],
      speech = i === 0,
      cloud = c.provider === "groq",
      models = speech ? whisper : installed;
    const available = speech
      ? d.whisper && d.speech[c.local_model]?.ready
      : d.ollama.running && installed.includes(c.local_model);
    const localSelect = (
      <select
        aria-label={names[i] + (cloud ? " fallback" : " local model")}
        value={c.local_model}
        onChange={(e) => change(op, { local_model: e.target.value })}
      >
        {[...new Set([...models, c.local_model])].map((n) => (
          <option key={n} value={n}>
            {speech ? "Whisper " : ""}
            {n}
            {!models.includes(n) ? " (missing)" : ""}
          </option>
        ))}
      </select>
    );
    return (
      <div className="model-section" key={op}>
        <h3>{names[i]}</h3>
        <strong className="chosen-model">
          {selection(p, op) === selection(d.settings, op) ? "Saved" : "Unsaved"}{" "}
          · {selection(p, op)}
        </strong>
        <small>
          {
            [
              "Microphone and system audio · decoding starts after Stop",
              "Correct grammar, punctuation and fillers while preserving meaning.",
              "Turn speech into structured notes, summaries and learning material.",
            ][i]
          }
        </small>
        <div className="model-toggle">
          {["groq", speech ? "local" : "ollama"].map((v, k) => (
            <button
              key={v}
              aria-pressed={v === c.provider}
              onClick={() => change(op, { provider: v })}
            >
              {v === c.provider && <span aria-hidden="true">✓ </span>}
              {k
                ? speech
                  ? "Local Whisper"
                  : "Ollama (Local)"
                : "Groq (Cloud)"}
            </button>
          ))}
        </div>
        {cloud ? (
          <select
            aria-label={names[i]}
            value={c.groq_model}
            onChange={(e) => change(op, { groq_model: e.target.value })}
          >
            {(speech ? d.voice : d.text).map((n) => (
              <option key={n} value={n}>
                {modelName(n)}
              </option>
            ))}
          </select>
        ) : (
          localSelect
        )}
        <small>
          {op === "refinement" && ["Off", "Verbatim"].includes(p.mode)
            ? "No text is sent for refinement in this mode."
            : cloud
              ? (d.key ? "Key configured" : "Missing Groq key") +
                " · sends " +
                (speech ? "audio" : "text") +
                " to Groq"
              : available
                ? "Ready · local only"
                : !speech && !d.ollama.running
                  ? "Ollama unavailable. Start Ollama and refresh."
                  : "Local model unavailable"}
        </small>
        {cloud ? (
          <details>
            <summary>
              Local fallback ·{" "}
              {c.allow_local_fallback
                ? available
                  ? c.local_model
                  : "not ready"
                : "off"}
            </summary>
            <label>
              <input
                type="checkbox"
                checked={c.allow_local_fallback}
                onChange={(e) =>
                  change(op, { allow_local_fallback: e.target.checked })
                }
              />{" "}
              Use local fallback
            </label>
            {localSelect}
          </details>
        ) : (
          buttons(speech, c.local_model)
        )}
        {speech ? (
          <details>
            <summary>Language and CPU</summary>
            <label>
              Language code{" "}
              <input
                placeholder="Auto"
                maxLength={3}
                value={p.language}
                onChange={(e) =>
                  edit({ ...p, language: e.target.value.trim().toLowerCase() })
                }
              />
            </label>
            {(["threads", "beam"] as const).map((k) => (
              <label key={k}>
                {k === "threads" ? "CPU threads" : "Beam size"}{" "}
                <input
                  type="number"
                  min={1}
                  max={k === "threads" ? 16 : 10}
                  value={p[k]}
                  onChange={(e) => edit({ ...p, [k]: Number(e.target.value) })}
                />
              </label>
            ))}
          </details>
        ) : (
          <>
            <select
              aria-label="Style"
              value={i === 1 ? p.mode : p.format}
              onChange={(e) =>
                edit({ ...p, [i === 1 ? "mode" : "format"]: e.target.value })
              }
            >
              {(i === 1
                ? [
                    "Off",
                    "Verbatim",
                    "Clean",
                    "Professional",
                    "Casual",
                    "Custom",
                  ]
                : ["Study", "Quick Summary", "Revision", "Meeting", "Custom"]
              ).map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
            {(i === 1 ? p.mode : p.format) === "Custom" && (
              <textarea
                placeholder="Your instructions"
                maxLength={1500}
                value={i === 1 ? p.refine_prompt : p.notes_prompt}
                onChange={(e) =>
                  edit({
                    ...p,
                    [i === 1 ? "refine_prompt" : "notes_prompt"]:
                      e.target.value,
                  })
                }
              />
            )}
            {i === 2 && (
              <label>
                <input
                  type="checkbox"
                  checked={p.references}
                  onChange={(e) => edit({ ...p, references: e.target.checked })}
                />{" "}
                Use original timed speech for references when available
              </label>
            )}
          </>
        )}
      </div>
    );
  }
  return (
    <div className="models">
      <div className="saved-models" aria-live="polite">
        <h3>Saved AI models</h3>
        {d.error ? (
          <small>{d.error}</small>
        ) : (
          ops.map((op, i) => (
            <div key={op}>
              <span>{["Transcription", "Refinement", "Magify"][i]}</span>
              <strong>{selection(d.settings, op)}</strong>
              {selection(d.settings, op) !== selection(p, op) && (
                <small>Unsaved → {selection(p, op)}</small>
              )}
            </div>
          ))
        )}
      </div>
      <details className="model-settings">
        <summary>AI Models{dirty ? " · Unsaved changes" : ""}</summary>
        <div className="model-bar">
          <button onClick={() => show(!manage)}>
            {manage ? "AI Models" : "Manage Local Models"}
          </button>
          <button onClick={refresh}>Refresh</button>
          <button
            disabled={saving}
            onClick={async () => {
              try {
                setSaving(true);
                const settings = await ai<Pref>("settings", p);
                set((old) => old && { ...old, settings, error: "" });
                say("Preferences saved for future jobs.");
              } catch {
                say("Check language, model and numeric limits.");
              } finally {
                setSaving(false);
              }
            }}
          >
            {saving ? "Saving…" : "Save Preferences"}
          </button>
          {key && (
            <button onClick={() => pollJob(key, true)}>Cancel task</button>
          )}
          <small role="status">
            {dirty ? "Unsaved changes · Save to apply. " : ""}
            {dirty && msg === "Preferences saved for future jobs." ? "" : msg}
          </small>
        </div>
        {manage && (
          <small>
            {d.ollama.running
              ? "Local runtime available · Ollama"
              : d.ollama.installed
                ? "Start Ollama, then refresh."
                : "Install Ollama from https://ollama.com/download/windows, then refresh."}{" "}
            · {d.whisper ? "Whisper CPU ready" : "Whisper runtime unavailable"}{" "}
            · {(d.free / 1e9).toFixed(1)} GB free
          </small>
        )}
        {!manage ? (
          <>
            {section("transcription", 0)}
            <h2>LLM Processing</h2>
            <label>
              Local context{" "}
              <input
                type="number"
                min={2048}
                max={32768}
                value={p.context}
                onChange={(e) =>
                  edit({ ...p, context: Number(e.target.value) })
                }
              />
            </label>
            {section("refinement", 1)}
            {section("magify", 2)}
          </>
        ) : (
          [
            whisper,
            [...new Set([...installed, ...Object.keys(d.suggested)])],
          ].map((list, index) => (
            <div key={index}>
              <h3>
                {index ? "Local Language Models" : "Speech Recognition Models"}
              </h3>
              {list.map((n) => (
                <div className="model-section" key={n}>
                  {n}
                  {buttons(!index, n)}
                  {(index ? ops.slice(1) : ops.slice(0, 1)).map((op) => (
                    <button
                      key={op}
                      onClick={() =>
                        change(op, {
                          local_model: n,
                          provider: index ? "ollama" : "local",
                        })
                      }
                    >
                      {p[op].local_model === n
                        ? p[op].provider === "groq"
                          ? p[op].allow_local_fallback
                            ? "Fallback · "
                            : "Use for "
                          : "Selected · "
                        : "Use for "}
                      {op}
                    </button>
                  ))}
                </div>
              ))}
            </div>
          ))
        )}
      </details>
    </div>
  );
}
