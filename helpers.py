# helpers.py
import subprocess

def format_srt_time(seconds):
    """Converts raw seconds into standard SRT timestamp format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis >= 1000:
        secs += 1; millis -= 1000
        if secs >= 60:
            minutes += 1; secs -= 60
            if minutes >= 60: hours += 1; minutes -= 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def get_ass_color(hex_color):
    """Converts standard hex colors to Advanced SubStation Alpha format."""
    hex_color = hex_color.lstrip('#')
    r, g, b = hex_color[0:2], hex_color[2:4], hex_color[4:6]
    return f"&H00{b}{g}{r}"
    
def get_video_duration(filepath, ffmpeg_path="ffmpeg"):
    """Uses FFmpeg probe to extract the true duration of a media file."""
    try:
        probe = subprocess.run([ffmpeg_path, "-i", filepath], stderr=subprocess.PIPE, text=True, errors='ignore')
        for line in probe.stderr.split('\n'):
            if "Duration:" in line:
                time_str = line.split("Duration:")[1].split(",")[0].strip()
                h, m, s = time_str.split(':')
                return float(h)*3600 + float(m)*60 + float(s)
    except:
        pass
    return 0.0