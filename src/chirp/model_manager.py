import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path
import httpx
from . import ai, local_llm, local_transcribe as whisper

performance = ai.ROOT/"ai-tests.json"


def inventory():
    try:
        import ctranslate2
        from faster_whisper import WhisperModel
        available = "int8" in ctranslate2.get_supported_compute_types("cpu")
    except Exception:
        available = False
    speech = {}
    for name,mb in ai.WHISPER.items():
        folder = whisper.path(name)
        speech[name] = dict(mb=mb,ready=whisper.installed(name),
                            size=sum(p.stat().st_size for p in folder.glob("*") if p.is_file()))
    try:
        prefs = ai.preferences()
        error = ""
    except ai.Problem as exc:
        error = str(exc)
        prefs = ai.Settings()
    try:
        tests = json.loads(performance.read_text())
    except Exception:
        tests = {}
    return dict(settings=prefs.model_dump(),error=error,ollama=local_llm.discover(),speech=speech,
                whisper=available,free=shutil.disk_usage(ai.ROOT.parent).free,
                tests=tests,suggested=ai.SUGGESTED,voice=ai.VOICE,text=ai.TEXT,
                key=bool(os.getenv("GROQ_API_KEY","").strip()))


def disk(folder, size):
    if shutil.disk_usage(folder).free < size + 256*2**20:
        raise ai.Problem("Insufficient free disk space.")


def download(job,name):
    repo = ("mobiuslabsgmbh" if name=="large-v3-turbo" else "Systran")+"/faster-whisper-"+name
    folder = whisper.path(name)
    folder.mkdir(parents=True,exist_ok=True)
    if whisper.installed(name):
        return
    with httpx.Client(follow_redirects=True,timeout=60) as client:
        info = client.get(f"https://huggingface.co/api/models/{repo}?blobs=true").raise_for_status().json()
        files = [f for f in info["siblings"] if f["rfilename"] in
                 ("config.json","tokenizer.json","vocabulary.txt","vocabulary.json",
                  "preprocessor_config.json","model.bin")]
        files.sort(key=lambda f:f["rfilename"]=="model.bin")
        total = sum(f["size"] for f in files)
        completed = 0
        for f in files:
            job.check()
            filename = f["rfilename"]
            target = folder/filename
            temp = folder/(filename+"."+info["sha"]+".part")
            if temp.is_symlink() or target.is_symlink():
                raise ai.Problem("Unexpected model link.")
            start = temp.stat().st_size if temp.exists() else 0
            disk(folder,total-completed-start)
            url = f"https://huggingface.co/{repo}/resolve/{info['sha']}/{filename}"
            if start != f["size"]:
                with client.stream("GET",url,headers={"Range":f"bytes={start}-"} if start else {}) as response:
                    response.raise_for_status()
                    with temp.open("ab" if response.status_code==206 else "wb") as out:
                        for data in response.iter_bytes(256*1024):
                            job.check()
                            out.write(data)
                            job.stage = f"Downloading {name} · {(completed+out.tell())*100//total}%"
            digest = f.get("lfs",{}).get("sha256")
            with temp.open("rb") as source:
                invalid = temp.stat().st_size!=f["size"] or (digest and hashlib.file_digest(source,"sha256").hexdigest()!=digest)
            if invalid:
                temp.unlink(missing_ok=True)
                raise ai.Problem("Download verification failed. Retry.")
            temp.replace(target)
            completed += f["size"]
    if not whisper.installed(name):
        raise ai.Problem("Model incomplete. Retry download.")


def manage(job, action, kind, name):
    speech = kind=="speech"
    job.stage = action.title()+" · "+name
    job.check()
    if speech:
        folder = whisper.path(name)
    elif not local_llm.discover()["running"]:
        raise ai.Problem("Start Ollama and refresh.")
    if action=="download":
        if speech:
            download(job,name)
        else:
            if name not in ai.SUGGESTED or name in local_llm.models():
                raise ai.Problem("Already installed or unsupported model.")
            store = Path(os.getenv("OLLAMA_MODELS",Path.home()/".ollama/models"))
            disk(store if store.exists() else Path.home(),ai.SUGGESTED[name]*10**6)
            with local_llm.client(90) as c, c.stream("POST","pull",json={"model":name,"stream":True}) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    job.check()
                    row = json.loads(line)
                    if "error" in row:
                        raise ai.Problem("Ollama download failed. Check disk or network.")
                    job.stage = row.get("status","Downloading")
                    if row.get("total"):
                        job.stage += f" · layer {100*row.get('completed',0)//row['total']}%"
                    if row.get("status")=="success":
                        return
                raise ai.Problem("Incomplete download.")
        return
    if not ai.HEAVY.acquire(False):
        raise ai.Problem("Local inference in progress. Try again after it finishes.")
    try:
        if action=="remove":
            if speech:
                whisper.release()
                if folder.exists():
                    for f in folder.iterdir():
                        if f.name in ("model.bin","config.json","tokenizer.json","vocabulary.txt","vocabulary.json","preprocessor_config.json") or f.name.endswith(".part"):
                            f.unlink()
            else:
                with local_llm.client() as c:
                    loaded = c.get("ps").raise_for_status().json()["models"]
                    if name not in local_llm.models() or any(m["name"]==name for m in loaded):
                        raise ai.Problem("Model loaded or unavailable. Wait for it to unload.")
                    c.request("DELETE","delete",json={"model":name}).raise_for_status()
            return
        start = time.monotonic()
        if speech:
            import numpy as np
            model = whisper.load(job,name)
            segments,_ = model.transcribe(np.zeros(16000,dtype="float32"),language="en",beam_size=1)
            for _ in segments:
                job.check()
        else:
            for part in local_llm.stream(job,name,[dict(role="user",content="Reply only OK.")]):
                job.emit(part)
            if not job.text:
                raise ai.Problem("Empty response.")
        elapsed = round(time.monotonic()-start,2)
        stats = json.loads(performance.read_text()) if performance.exists() else {}
        stats[name] = elapsed
        performance.write_text(json.dumps(stats))
        job.notice = f"Test completed in {elapsed}s"
    finally:
        ai.HEAVY.release()
