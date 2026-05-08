# render_engine.py
import os
import subprocess
import threading
import textwrap
import random
import logging
import wave
import numpy as np

# Import our separated configs and tools
from settings import THEMES
from helpers import format_srt_time, get_ass_color, get_video_duration

try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False


class VertexRenderEngine:
    def __init__(self, export_dir, logger, ffmpeg_path="ffmpeg"):
        self.export_dir = export_dir
        self.logger = logger
        self.ffmpeg_path = ffmpeg_path
        self.whisper_model = None
        self.current_render_process = None
        self.cancel_render_flag = False

    def start_render(self, render_queue, callbacks):
        """Starts the render queue in a background thread to prevent UI freezing."""
        self.cancel_render_flag = False
        threading.Thread(target=self._process_queue, args=(render_queue, callbacks), daemon=True).start()

    def cancel_render(self):
        """Terminates the active FFmpeg process."""
        if self.current_render_process:
            self.cancel_render_flag = True
            try:
                self.current_render_process.terminate()
            except Exception:
                pass
            self.logger.warning("\n>>> RENDER CANCELLED BY USER <<<")

    def _process_queue(self, render_queue, callbacks):
        """The core multi-threaded FFmpeg rendering loop."""
        
        # Safely extract callback functions provided by the UI
        on_status = callbacks.get('on_status', lambda text: None)
        on_progress = callbacks.get('on_progress', lambda pct: None)
        on_complete = callbacks.get('on_complete', lambda: None)
        on_error = callbacks.get('on_error', lambda msg: None)

        self.logger.info(">>> RENDER ENGINE STARTED...")
        
        for idx, job in enumerate(render_queue):
            if self.cancel_render_flag: break
            
            self.logger.info(f"\n--- PROCESSING CLIP {idx+1}/{len(render_queue)} ---")
            on_status(f"Rendering Clip {idx+1}/{len(render_queue)}")
            
            name, ext = os.path.splitext(job['filename'])
            
            counter = 1
            save_path = os.path.join(self.export_dir, f"{name}_VertexClip_{counter}{ext}")
            while os.path.exists(save_path):
                counter += 1
                save_path = os.path.join(self.export_dir, f"{name}_VertexClip_{counter}{ext}")

            hex_col = THEMES.get(job['theme'], "#ec4899")
            ass_col = get_ass_color(hex_col)

            true_dur = get_video_duration(job['file'], self.ffmpeg_path)
            
            # Fallback duration if probe fails
            fps = job.get('fallback_fps', 30)
            total_frames = job.get('fallback_total_frames', 30)
            total_vid_dur = true_dur if true_dur > 0 else (total_frames / fps if fps > 0 else 1.0)
            
            start_sec = float(job['start']) if job['start'] else 0.0
            end_sec = float(job['end']) if job['end'] else total_vid_dur
            clip_duration = end_sec - start_sec
            if clip_duration <= 0: clip_duration = 1.0 

            mode = job.get('aspect', 'Freeform')
            quality = job.get('quality', 'FHD (1080p)')
            orig_w, orig_h = job.get('orig_w', 1920), job.get('orig_h', 1080)

            if "9:16" in mode: target_ratio = 9/16; base_w, base_h = 1080, 1920
            elif "16:9" in mode: target_ratio = 16/9; base_w, base_h = 1920, 1080
            elif "4:5" in mode: target_ratio = 4/5; base_w, base_h = 1080, 1350
            elif "1:1" in mode: target_ratio = 1/1; base_w, base_h = 1080, 1080
            else:
                content_w = job['box1']['w'] if job['is_cropping'] else orig_w
                content_h = job['box1']['h'] if job['is_cropping'] else orig_h
                if content_w <= 0 or content_h <= 0: content_w, content_h = orig_w, orig_h
                target_ratio = content_w / content_h
                
                if content_w >= content_h:
                    base_w = 1920
                    base_h = int(1920 / target_ratio)
                else:
                    base_h = 1920
                    base_w = int(1920 * target_ratio)
                base_w -= base_w % 2
                base_h -= base_h % 2

            if "Original" in quality:
                if "Freeform" in mode:
                    out_w = job['box1']['w'] if job['is_cropping'] else orig_w
                    out_h = job['box1']['h'] if job['is_cropping'] else orig_h
                else:
                    if orig_w / orig_h > target_ratio:
                        out_h = orig_h
                        out_w = int(orig_h * target_ratio)
                    else:
                        out_w = orig_w
                        out_h = int(orig_w / target_ratio)
                out_w -= out_w % 2
                out_h -= out_h % 2
            else:
                scale_factor = 1.0
                if "HD (720p)" in quality: scale_factor = 720 / 1080
                elif "SD (480p)" in quality: scale_factor = 480 / 1080
                out_w = int(base_w * scale_factor)
                out_h = int(base_h * scale_factor)
                out_w -= out_w % 2
                out_h -= out_h % 2

            srt_filename = f"temp_subs_{idx}.srt"
            srt_path = os.path.join(self.export_dir, srt_filename)
            has_subtitles = False
            
            if job['ai_captions'] and WHISPER_AVAILABLE:
                if self.cancel_render_flag: break
                
                self.logger.info("[WHISPER] Extracting Audio...")
                on_status("🤖 Transcribing Audio...")
                
                temp_audio = os.path.join(self.export_dir, "temp_audio.wav")
                ext_cmd = [self.ffmpeg_path, "-y"]
                if job['start']: ext_cmd.extend(["-ss", str(job['start'])])
                if job['end']: ext_cmd.extend(["-to", str(job['end'])])
                ext_cmd.extend(["-i", job['file'], "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", temp_audio])
                subprocess.run(ext_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                
                if not os.path.exists(temp_audio) or os.path.getsize(temp_audio) < 1000:
                    self.logger.warning("[WHISPER] No audio track found. Skipping transcription.")
                    with open(srt_path, "w", encoding="utf-8") as srt_file:
                        srt_file.write("1\n00:00:00,000 --> 00:00:01,000\n \n\n")
                    has_subtitles = True
                else:
                    if self.whisper_model is None:
                        device_target = "cuda" if job.get('gpu_render') else "cpu"
                        self.logger.info(f"[WHISPER] Loading AI Model into memory (Using: {device_target.upper()})...")
                        try:
                            self.whisper_model = whisper.load_model("base", device=device_target)
                        except Exception as e:
                            self.logger.warning(f"GPU Whisper failed, safely falling back to CPU: {e}")
                            self.whisper_model = whisper.load_model("base", device="cpu")
                    
                    # BYPASS: Read WAV directly into a NumPy array so Whisper doesn't call its hardcoded FFmpeg
                    with wave.open(temp_audio, 'rb') as wav_file:
                        frames = wav_file.readframes(wav_file.getnframes())
                        # Convert raw audio bytes to a float32 array between -1.0 and 1.0 (Whisper's required format)
                        audio_array = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
                    
                    transcribe_args = {"audio": audio_array}
                    lang_code = {"English": "en", "Spanish": "es", "French": "fr", "Hindi": "hi"}.get(job['sub_lang'], None)
                    if lang_code: transcribe_args["language"] = lang_code
                    
                    self.logger.info(f"[WHISPER] Transcribing ({job['sub_lang']})...")
                    
                    try:
                        result = self.whisper_model.transcribe(
                            **transcribe_args, 
                            fp16=False, 
                            word_timestamps=True,
                            condition_on_previous_text=False,
                            no_speech_threshold=0.65
                        )
                    except TypeError:
                        result = self.whisper_model.transcribe(
                            **transcribe_args, 
                            fp16=False,
                            condition_on_previous_text=False,
                            no_speech_threshold=0.65
                        )
                    
                    with open(srt_path, "w", encoding="utf-8", newline='\n') as srt_file:
                        segments = result.get("segments", [])
                        if not segments:
                            srt_file.write("1\n00:00:00,000 --> 00:00:01,000\n \n\n")
                        else:
                            sub_idx = 1
                            for segment in segments:
                                if "words" in segment and segment["words"]:
                                    current_chunk = []
                                    chunk_start = -1
                                    
                                    for w in segment["words"]:
                                        word_text = w["word"].strip()
                                        if not word_text: continue
                                        
                                        if chunk_start == -1:
                                            chunk_start = w["start"]
                                        
                                        current_chunk.append(word_text)
                                        chunk_end = w["end"]
                                        
                                        if len(current_chunk) >= 5:
                                            start_str = format_srt_time(chunk_start)
                                            end_str = format_srt_time(chunk_end)
                                            text = " ".join(current_chunk)
                                            wrapped_text = "\n".join(textwrap.wrap(text, width=40))
                                            srt_file.write(f"{sub_idx}\n{start_str} --> {end_str}\n{wrapped_text}\n\n")
                                            sub_idx += 1
                                            current_chunk = []
                                            chunk_start = -1
                                    
                                    if current_chunk:
                                        start_str = format_srt_time(chunk_start)
                                        end_str = format_srt_time(segment["words"][-1]["end"])
                                        text = " ".join(current_chunk)
                                        wrapped_text = "\n".join(textwrap.wrap(text, width=40))
                                        srt_file.write(f"{sub_idx}\n{start_str} --> {end_str}\n{wrapped_text}\n\n")
                                        sub_idx += 1
                                else:
                                    start_val = segment["start"]
                                    if start_val == 0.0 and segment["end"] > 4.0:
                                        start_val = segment["end"] - 2.0 
                                        if start_val < 0: start_val = 0.0
                                    
                                    start_str = format_srt_time(start_val)
                                    end_str = format_srt_time(segment["end"])
                                    text = segment['text'].strip()
                                    if not text: text = " "
                                    wrapped_text = "\n".join(textwrap.wrap(text, width=40))
                                    srt_file.write(f"{sub_idx}\n{start_str} --> {end_str}\n{wrapped_text}\n\n")
                                    sub_idx += 1
                                    
                    os.remove(temp_audio)
                    self.logger.info("[WHISPER] Subtitles generated successfully!")
                    has_subtitles = True

            if self.cancel_render_flag: break

            self.logger.info("[FFMPEG] Building Filter Graph...")
            on_status("🎥 Applying Themes & Exporting...")
            cmd = [self.ffmpeg_path, "-y"]
            
            if job['start']: cmd.extend(["-ss", str(job['start'])])
            if job['end']: cmd.extend(["-to", str(job['end'])])
            cmd.extend(["-i", job['file']])

            input_idx = 1
            
            if job['bg_audio']:
                cmd.extend(["-i", job['bg_audio']])
                input_idx += 1

            logo_input = None
            if job.get('logo_path'):
                cmd.extend(["-i", job['logo_path']])
                logo_input = input_idx
                input_idx += 1

            filters = []
            audio_filters = []
            current_node = "0:v"
            
            if job['is_cropping']:
                b1 = job['box1']
                if job['layout'] == "Split-Screen" and job['box2']:
                    b2 = job['box2']
                    filters.append(f"[{current_node}]crop={b1['w']}:{b1['h']}:{b1['x']}:{b1['y']},setsar=1[top]")
                    filters.append(f"[{current_node}]crop={b2['w']}:{b2['h']}:{b2['x']}:{b2['y']},scale={b1['w']}:{b1['h']},setsar=1[bottom]")
                    filters.append(f"[top][bottom]vstack[v_cropped]")
                else:
                    filters.append(f"[{current_node}]crop={b1['w']}:{b1['h']}:{b1['x']}:{b1['y']},setsar=1[v_cropped]")
                current_node = "v_cropped"
            else:
                filters.append(f"[{current_node}]setsar=1[v_nocrop]")
                current_node = "v_nocrop"

            framing_strategy = job.get('framing', 'Fill Screen (Zoom)')
            
            if framing_strategy == 'Fill Screen (Zoom)':
                filters.append(f"[{current_node}]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h},setsar=1[v_framed]")
                current_node = "v_framed"
            else:
                bg_style = job.get('bg_style', 'Black')
                
                if bg_style == "Blur":
                    bg_w, bg_h = int(out_w/4), int(out_h/4)
                    filters.append(f"[0:v]scale={bg_w}:{bg_h},boxblur=5:1,scale={out_w}:{out_h}:flags=fast_bilinear,setsar=1[bg]")
                elif bg_style == "White":
                    filters.append(f"color=c=white:s={out_w}x{out_h}:d={clip_duration},setsar=1[bg]")
                elif "Purple" in bg_style: 
                    filters.append(f"color=c=#1E0B36:s=1x1:d={clip_duration}[top];color=c=#0B0416:s=1x1:d={clip_duration}[bot];[top][bot]vstack,scale={out_w}:{out_h}:flags=bicubic,setsar=1[bg]")
                elif "Green" in bg_style:  
                    filters.append(f"color=c=#0D2818:s=1x1:d={clip_duration}[top];color=c=#040C07:s=1x1:d={clip_duration}[bot];[top][bot]vstack,scale={out_w}:{out_h}:flags=bicubic,setsar=1[bg]")
                elif "Grey" in bg_style:   
                    filters.append(f"color=c=#1C1E26:s=1x1:d={clip_duration}[top];color=c=#0A0B10:s=1x1:d={clip_duration}[bot];[top][bot]vstack,scale={out_w}:{out_h}:flags=bicubic,setsar=1[bg]")
                else:
                    filters.append(f"color=c=black:s={out_w}x{out_h}:d={clip_duration},setsar=1[bg]")

                filters.append(f"[{current_node}]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,setsar=1[v_scaled]")
                filters.append(f"[bg][v_scaled]overlay=(W-w)/2:(H-h)/2[v_framed]")
                current_node = "v_framed"

            if job['watermark']:
                wm = job['watermark'].replace("'", "\u2019").replace(":", "\\:") 
                font_map = {"Impact": "impact.ttf", "Arial": "arial.ttf", "Verdana": "verdana.ttf", "Comic Sans MS": "comic.ttf"}
                fname = font_map.get(job['font'], "arial.ttf")
                
                base_font_path = f"C:/Windows/Fonts/{fname}"
                if not os.path.exists(base_font_path):
                    base_font_path = "C:/Windows/Fonts/arial.ttf"
                
                font_path_esc = base_font_path.replace(":", "\\:")
                
                alpha = job['wm_alpha']
                wm_size = job['wm_size']
                
                style_params = f"fontcolor={hex_col}@{alpha}:fontsize={wm_size}:bordercolor=black@{alpha}:borderw=1:shadowcolor=black@{alpha * 0.7:.1f}:shadowx=2:shadowy=2"
                filters.append(f"[{current_node}]drawtext=fontfile='{font_path_esc}':{style_params}:text='{wm}':x=(w-tw)/2:y=h-th-100[v_wm]")
                current_node = "v_wm"

            if job.get('logo_path') and logo_input is not None:
                target_w = out_w if out_w else 1080
                pixel_w = int(target_w * job['logo_size'])
                l_alpha = job['logo_alpha']
                
                filters.append(f"[{logo_input}:v]format=rgba,colorchannelmixer=aa={l_alpha},scale={pixel_w}:-1[logo_scaled]")
                filters.append(f"[{current_node}][logo_scaled]overlay=W-w-30:30[v_logo]")
                current_node = "v_logo"

            if has_subtitles:
                sub_size = job['sub_size']
                selected_font = job['font'] 
                
                srt_path_esc = srt_filename.replace("\\", "/").replace(":", "\\:")
                
                sub_style = f"Fontname={selected_font},FontSize={sub_size},PrimaryColour={ass_col},OutlineColour=&H00000000,BorderStyle=1,Outline=1.5,Shadow=1,MarginV=40,Alignment=2"
                filters.append(f"[{current_node}]subtitles='{srt_path_esc}':force_style='{sub_style}'[v_sub]")
                current_node = "v_sub"

            if job['progress_bar']:
                filters.append(f"color=c={hex_col}@0.9:s=4000x15:d={clip_duration}[bar]")
                pb_filter = f"[{current_node}][bar]overlay=x='-w+W*(t/{clip_duration})':y=H-h:shortest=1[v_pb]"
                filters.append(pb_filter)
                current_node = "v_pb"

            # --- ANTI-SHADOWBAN ENGINE ---
            if job.get('anti_shadowban'):
                self.logger.info("[BYPASS] Generating microscopic pixel variation for unique MD5 hash...")
                rb = round(random.uniform(0.005, 0.02), 3) 
                rs = round(random.uniform(1.01, 1.04), 3)
                bypass_filter = f"[{current_node}]scale=w=iw*1.01:h=ih*1.01,crop=w=iw/1.01:h=ih/1.01:x=(in_w-out_w)/2:y=(in_h-out_h)/2,eq=brightness={rb}:saturation={rs}[v_shadow]"
                filters.append(bypass_filter)
                current_node = "v_shadow"
                cmd.extend(["-map_metadata", "-1"]) 

            has_audio_stream = True
            try:
                probe = subprocess.run([self.ffmpeg_path, "-i", job['file']], stderr=subprocess.PIPE, text=True)
                if "Audio:" not in probe.stderr:
                    has_audio_stream = False
            except: pass

            final_audio_node = None
            orig_a_node = "0:a"
            mute_orig = job['mute_orig']
            
            if not has_audio_stream:
                mute_orig = True
                
            has_bgm = bool(job['bg_audio'])

            if not mute_orig and job['remove_silence']:
                audio_filters.append(f"[{orig_a_node}]silenceremove=stop_periods=-1:stop_duration=1.0:stop_threshold=-30dB[orig_cut]")
                orig_a_node = "orig_cut"

            if has_bgm:
                bgm_vol = job['bgm_vol']
                audio_filters.append(f"[1:a]volume={bgm_vol}[bgm_v]")

                if mute_orig:
                    final_audio_node = "bgm_v"
                else:
                    if job['ducking']:
                        audio_filters.append(f"[bgm_v][{orig_a_node}]sidechaincompress=threshold=0.05:ratio=4.0:release=250[bgm_ducked]")
                        audio_filters.append(f"[{orig_a_node}][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2[a_mixed]")
                        audio_filters.append(f"[a_mixed]volume=2.0[a_out]")
                        final_audio_node = "a_out"
                    else:
                        audio_filters.append(f"[{orig_a_node}][bgm_v]amix=inputs=2:duration=first:dropout_transition=2[a_mixed]")
                        audio_filters.append(f"[a_mixed]volume=2.0[a_out]")
                        final_audio_node = "a_out"
            else:
                if not mute_orig:
                    if orig_a_node != "0:a":
                        final_audio_node = orig_a_node

            if job.get('fade_out'):
                fade_start = max(0.0, clip_duration - 0.5)
                filters.append(f"[{current_node}]fade=t=out:st={fade_start}:d=0.5[v_fade]")
                current_node = "v_fade"
                
                if not mute_orig and final_audio_node is None:
                    audio_filters.append(f"[0:a]afade=t=out:st={fade_start}:d=0.5[a_fade]")
                    final_audio_node = "a_fade"
                elif final_audio_node is not None:
                    audio_filters.append(f"[{final_audio_node}]afade=t=out:st={fade_start}:d=0.5[a_fade]")
                    final_audio_node = "a_fade"

            all_filters = filters + audio_filters
            if all_filters:
                cmd.extend(["-filter_complex", ";".join(all_filters)])

            cmd.extend(["-map", f"[{current_node}]"])

            if final_audio_node:
                cmd.extend(["-map", f"[{final_audio_node}]"])
                cmd.extend(["-c:a", "aac", "-b:a", "192k"])
            elif mute_orig:
                cmd.append("-an")
            else:
                cmd.extend(["-map", "0:a?"])
                cmd.extend(["-c:a", "copy"])

            # --- SMART GPU RENDER ENGINE ---
            vcodec = "libx264"
            if job.get('gpu_render'):
                try:
                    probe = subprocess.run([self.ffmpeg_path, "-encoders"], capture_output=True, text=True, errors='ignore')
                    if "h264_nvenc" in probe.stdout: vcodec = "h264_nvenc"
                    elif "h264_amf" in probe.stdout: vcodec = "h264_amf"
                    elif "h264_videotoolbox" in probe.stdout: vcodec = "h264_videotoolbox"
                    elif "h264_qsv" in probe.stdout: vcodec = "h264_qsv"
                except: pass
                
            cmd.extend(["-c:v", vcodec])
            
            if vcodec == "libx264":
                cmd.extend(["-preset", "fast", "-crf", "18"])
            else:
                cmd.extend(["-b:v", "8M"]) 
                
            cmd.extend(["-pix_fmt", "yuv420p"])
            cmd.append("-shortest") 
            cmd.extend(["-progress", "pipe:1"]) 
            cmd.append(save_path)

            self.logger.info(f"[FFMPEG] Starting Render Engine using {vcodec}...")
            
            try:
                self.current_render_process = subprocess.Popen(
                    cmd, 
                    stdout=subprocess.PIPE, 
                    stderr=subprocess.STDOUT, 
                    text=True, 
                    cwd=self.export_dir, 
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                    encoding='utf-8',
                    errors='replace'
                )
                
                for line in self.current_render_process.stdout:
                    if self.cancel_render_flag: break
                    
                    line = line.strip()
                    if line.startswith("out_time_us="):
                        try:
                            us_str = line.split("=")[1]
                            if us_str != "N/A":
                                current_sec = int(us_str) / 1000000.0
                                progress_pct = min(current_sec / clip_duration, 1.0)
                                on_progress(progress_pct)
                        except ValueError: pass
                    elif line and not any(x in line for x in ["frame=", "fps=", "bitrate=", "speed=", "out_time="]):
                        if any(err in line.lower() for err in ["error", "warning", "failed", "invalid"]):
                            self.logger.warning(f"Engine Log: {line}")
                
                if self.cancel_render_flag: 
                    continue

                self.current_render_process.wait()
                
                if self.current_render_process.returncode != 0:
                    raise subprocess.CalledProcessError(self.current_render_process.returncode, cmd)
                
                on_progress(1.0)
                self.logger.info(f"[SUCCESS] Clip {idx+1} Rendered Successfully!\n")

            except subprocess.CalledProcessError as e:
                if not self.cancel_render_flag:
                    self.logger.error(f"\n[CRITICAL ERROR] Render Failed with code {e.returncode}")
                    on_error("Check the Terminal Logs for details.")
                continue
            
            if os.path.exists(srt_path):
                os.remove(srt_path)

        if not self.cancel_render_flag:
            self.logger.info(">>> ALL JOBS FINISHED. <<<")
            on_complete()