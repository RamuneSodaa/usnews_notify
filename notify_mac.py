
import platform, subprocess

def notify(title: str, subtitle: str = "", message: str = "", url: str = ""):
    # Use pync if available; fallback to AppleScript
    try:
        import pync
        pync.Notifier.notify(message, title=title, subtitle=subtitle, open=url if url else None, sound="default")
        return
    except Exception:
        pass
    if platform.system() == "Darwin":
        script = f'display notification "{message}" with title "{title}" subtitle "{subtitle}"'
        if url:
            script += f' sound name "default"'
        subprocess.run(["osascript", "-e", script])
