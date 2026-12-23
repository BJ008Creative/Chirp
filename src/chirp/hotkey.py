import keyboard
import threading

from chirp.recorder import AudioRecorder
from chirp.main import pipeline


recorder = AudioRecorder()
lock = threading.Lock()


def toggle_recording():
    print("Hotkey detected!", flush=True)

    if not lock.acquire(blocking=False):
        print("Chirp is busy. Please wait.")
        return

    try:
        if not recorder.is_recording:
            recorder.start()

        else:
            audio = recorder.stop()

            if audio is not None:
                audio_path = recorder.save(audio)
                pipeline(audio_path)

    except Exception as error:
        print("Error:", error)

    finally:
        lock.release()


if __name__ == "__main__":
    print("Chirp is running!")
    print("Ctrl + Shift + Space: Start/stop recording")
    print("Ctrl + Shift + Q: Quit")

    keyboard.add_hotkey(
        "ctrl+shift+space",
        toggle_recording,

    )

    keyboard.wait("ctrl+shift+q")

    keyboard.unhook_all_hotkeys()

    with lock:
        if recorder.is_recording:
            recorder.stop()
