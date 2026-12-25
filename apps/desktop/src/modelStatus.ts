export function modelName(name: string) {
  return (
    (
      {
        "whisper-large-v3-turbo": "Whisper Large V3 Turbo",
        "whisper-large-v3": "Whisper Large V3",
        "openai/gpt-oss-20b": "GPT-OSS 20B",
        "openai/gpt-oss-120b": "GPT-OSS 120B",
      } as Record<string, string>
    )[name] ?? name
  );
}
export function completionNotice(notice = "") {
  if (notice.includes("Raw text saved."))
    return "Raw text saved. Refinement didn’t finish.";
  if (notice.includes("Clipboard unavailable"))
    return "Saved. Couldn’t copy to the clipboard.";
  if (notice.includes("Trying local")) return "Saved using local fallback.";
  return "";
}

export function savedStatus(view: string, model?: string, notice = "") {
  if (view === "transcript") return "Earlier saved edit";
  if (!model) {
    if (view !== "refined" || !notice.includes("Raw text saved.")) return "";
    if (notice.includes("Cancelled"))
      return "Refinement cancelled. Raw text was kept.";
    return notice.includes("Trying local refinement")
      ? "Refinement failed on Groq and locally. Raw text was kept."
      : "Refinement failed. Raw text was kept.";
  }
  if (model === "Off" || model === "Verbatim")
    return model === "Off" ? "Refinement was off." : "Verbatim · No AI edits";
  const [provider, name] = model.split(" · ");
  const source =
    provider === "Groq"
      ? "Groq cloud"
      : provider === "Ollama"
        ? "Local Ollama"
        : "Local Whisper";
  const action =
    view === "magic"
      ? "Magic Notes generated"
      : view === "raw"
        ? "Transcribed"
        : "Refined";
  if (
    view === "raw" &&
    provider === "Groq" &&
    notice.includes("Trying local transcription")
  )
    return "Transcribed using Groq and local fallback";
  return action + " by " + source + " · " + modelName(name || model);
}

export function liveStage(stage: string) {
  return stage
    .replace("Groq · ", "Groq cloud · ")
    .replace("Ollama · ", "local Ollama · ")
    .replace("with Whisper · ", "with local Whisper · ")
    .replace(/openai\/gpt-oss-\d+b|whisper-large-v3(-turbo)?/g, modelName);
}
