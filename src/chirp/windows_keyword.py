"""Windows System.Speech fallback. The listener owns the input queue."""
import os
import subprocess
from threading import Event, Thread

import numpy as np
# Only this static program is executed. The phrase is data, never script text.
PROGRAM = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
Add-Type -TypeDefinition @'
using System;
using System.IO;
public class LivePcm : Stream {
    private readonly Stream input = Console.OpenStandardInput();
    private long position;
    public override long Position { get { return position; } set { Seek(value, SeekOrigin.Begin); } }
    public override bool CanRead { get { return true; } }
    public override bool CanWrite { get { return false; } }
    public override bool CanSeek { get { return false; } }
    public override long Length { get { return long.MaxValue; } }
    public override int Read(byte[] b, int off, int count) {
        int n = 0;
        while (n < count) {
            int read = input.Read(b, off+n, count-n);
            if (read == 0) break;
            n += read;
        }
        position += n;
        return n;
    }
    public override long Seek(long offset, SeekOrigin origin) {
        if ((origin == SeekOrigin.Current && offset == 0) ||
            (origin == SeekOrigin.Begin && offset == position)) return position;
        throw new NotSupportedException();
    }
    public override void Flush() {}
    public override void SetLength(long n) { throw new NotSupportedException(); }
    public override void Write(byte[] b, int off, int count) { throw new NotSupportedException(); }
}
'@
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
    16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono)
$confidence = [double]::Parse($env:CHIRP_CONFIDENCE, [cultureinfo]::InvariantCulture)
$phrase = $env:CHIRP_STOP_PHRASE
$builder = New-Object System.Speech.Recognition.GrammarBuilder
$builder.Culture = $engine.RecognizerInfo.Culture
$builder.Append($phrase)
$engine.LoadGrammar([System.Speech.Recognition.Grammar]::new($builder))
$engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
$engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(180)
$engine.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(300)
$engine.SetInputToAudioStream([LivePcm]::new(), $format)
$pattern = '(?<!\w)' + [regex]::Escape($phrase) + '(?!\w)'
[Console]::WriteLine('ready')
while ($true) {
    $result = $engine.Recognize([TimeSpan]::FromSeconds(30))
    if ($result -and $result.Confidence -ge $confidence -and $result.Text -match $pattern) {
        [Console]::WriteLine('match')
        break
    }
}
$engine.Dispose()
"""



class WindowsDetector:
    def __init__(self, phrase, confidence):
        self.done = Event()
        self.matched = False
        self.process = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", PROGRAM],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ, "CHIRP_STOP_PHRASE": phrase, "CHIRP_CONFIDENCE": str(confidence)},
        )
        Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        try:
            with self.process.stdout as out:
                if out.readline().strip() == b"ready":
                    self.matched = out.readline().strip() == b"match"
        finally:
            self.done.set()

    def accept(self, chunk):
        if not self.done.is_set():
            try:
                pcm = (np.clip(chunk, -1, 1) * 32767).astype("<i2")
                self.process.stdin.write(pcm.tobytes())
                self.process.stdin.flush()
            except OSError:
                self.done.wait(0.5)
                if not self.matched:
                    raise
        return self.check()

    def check(self):
        if self.done.is_set() and not self.matched:
            raise RuntimeError("System.Speech stopped unexpectedly")
        return self.matched

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
        self.process.wait(timeout=3)
        try:
            self.process.stdin.close()
        except OSError:
            pass
