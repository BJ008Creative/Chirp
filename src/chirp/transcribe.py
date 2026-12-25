from pathlib import Path
from groq import Groq
from .ai import Job, current, route, VOICE
from .local_transcribe import decode

STT_MODELS = VOICE


def transcribe_audio(audio_path, timestamps=False, word_timestamps=False):
    job = current.get() or Job()
    path = Path(audio_path)

    def cloud(model):
        kwargs = {"language":job.settings.language} if job.settings.language else {}
        with Groq(timeout=60.0,max_retries=0) as client:
            response = client.audio.transcriptions.create(
                file=("audio.wav",path.read_bytes()),model=model,response_format="verbose_json",
                **kwargs)
        first = len(job.segments)
        for segment in response.segments or []:
            data = segment if isinstance(segment,dict) else segment.model_dump()
            job.segment(data["start"],data["end"],data["text"])
        if not response.segments:
            job.raw = (job.raw+" "+response.text).strip()
        return {"text":response.text,"segments":job.segments[first:]}

    result = route(job,"transcription",cloud,lambda m:decode(job,m,path,word_timestamps))
    return result if timestamps else result["text"]
