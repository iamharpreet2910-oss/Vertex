# app_window.py
import os
import cv2
import json
import logging
import imageio_ffmpeg
import customtkinter as ctk
from tkinter import filedialog, messagebox, Canvas
from PIL import Image, ImageTk

# Import our separated modules
from settings import THEMES, COLORS
from render_engine import VertexRenderEngine

try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False


class CreatorProApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Vertex - Premium AI Reframing Engine")
        self.geometry("1450x850")
        self.minsize(1200, 750)
        
        self.configure(fg_color=COLORS["bg_main"])

        # State Variables
        self.current_video_path = None
        self.cap = None
        self.total_frames = 0
        self.fps = 0
        self.render_queue = []
        self.ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
        
        self.export_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Vertex_Exports")
        os.makedirs(self.export_dir, exist_ok=True)
        
        # Canvas & Cropping Variables
        self.active_box = 1 
        self.rect1 = None
        self.rect2 = None
        self.box1_coords = {"x": 0, "y": 0, "w": 0, "h": 0}
        self.box2_coords = {"x": 0, "y": 0, "w": 0, "h": 0}
        self.start_x = self.start_y = 0
        self.ratio = 1.0
        self.img_offset_x = self.img_offset_y = 0
        self.orig_w = self.orig_h = 0
        self.current_frame_image = None
        
        # Playback Tracking
        self.is_playing = False
        self.play_job = None
        
        # UI & Engine Components
        self.logo_path = None
        self.console_window = None
        self.console_textbox = None
        self.placeholder_text_id = None 
        
        self.setup_logger()
        
        # Initialize our separated Engine
        self.engine = VertexRenderEngine(self.export_dir, self.logger, self.ffmpeg_path)
        
        self.setup_ui()
        
    def setup_logger(self):
        self.logger = logging.getLogger("VertexLogger")
        self.logger.setLevel(logging.DEBUG)

        class ConsoleUIHandler(logging.Handler):
            def __init__(self, app):
                super().__init__()
                self.app = app
            def emit(self, record):
                msg = self.format(record)
                self.app._append_to_console(msg)

        self.ui_handler = ConsoleUIHandler(self)
        self.ui_handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)s | %(message)s', datefmt='%H:%M:%S'))
        self.logger.addHandler(self.ui_handler)

        file_handler = logging.FileHandler(os.path.join(self.export_dir, "vertex_render.log"))
        file_handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)s | %(filename)s:%(lineno)d | %(message)s'))
        self.logger.addHandler(file_handler)

    def _append_to_console(self, text):
        def update():
            if self.console_window and self.console_window.winfo_exists():
                self.console_textbox.insert("end", text + "\n")
                self.console_textbox.see("end")
            print(text)
        self.after(0, update)

    def setup_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1) 
        
        # --- LEFT PANEL ---
        self.left_container = ctk.CTkFrame(self, width=420, corner_radius=0, fg_color=COLORS["bg_panel"])
        self.left_container.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        self.left_container.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(self.left_container, text="✨ VERTEX PRO", font=ctk.CTkFont(family="Helvetica", size=24, weight="bold"), text_color=COLORS["accent_neon"]).grid(row=0, column=0, pady=(25, 10))
        
        self.tabs = ctk.CTkTabview(self.left_container, fg_color="transparent", bg_color="transparent", 
                                   segmented_button_fg_color=COLORS["bg_elements"], 
                                   segmented_button_selected_color=COLORS["accent_neon"], 
                                   segmented_button_selected_hover_color=COLORS["accent_hover"],
                                   segmented_button_unselected_color=COLORS["bg_elements"],
                                   text_color="#FFFFFF") 
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=15, pady=5)
        
        self.tab_canvas = self.tabs.add("🎬 Canvas")
        self.tab_fx = self.tabs.add("✨ FX/Audio")
        self.tab_brand = self.tabs.add("💎 Branding")

        self.scroll_canvas = ctk.CTkScrollableFrame(self.tab_canvas, fg_color="transparent")
        self.scroll_canvas.pack(fill="both", expand=True)
        self.scroll_fx = ctk.CTkScrollableFrame(self.tab_fx, fg_color="transparent")
        self.scroll_fx.pack(fill="both", expand=True)
        self.scroll_brand = ctk.CTkScrollableFrame(self.tab_brand, fg_color="transparent")
        self.scroll_brand.pack(fill="both", expand=True)

        # TAB 1: CANVAS
        self.add_header(self.scroll_canvas, "1. Media Source")
        self.browse_btn = ctk.CTkButton(self.scroll_canvas, text="📁 Batch Import Videos", fg_color="#8A2BE2", hover_color="#5D1E99", text_color="white", height=45, corner_radius=8, font=ctk.CTkFont(size=14, weight="bold"), command=self.load_video)
        self.browse_btn.pack(fill="x", padx=10, pady=(5, 5))
        self.file_label = ctk.CTkLabel(self.scroll_canvas, text="No video loaded", text_color="#C5C6C7", wraplength=300)
        self.file_label.pack(padx=10, pady=(0, 20))

        self.add_header(self.scroll_canvas, "2. Framing & Layout")
        self.framing_var = ctk.StringVar(value="Fill Screen (Zoom)")
        framing_options = ["Fill Screen (Zoom)", "Crop + BG Fill", "Fit Full (No Crop)"]
        self.framing_menu = ctk.CTkOptionMenu(self.scroll_canvas, values=framing_options, variable=self.framing_var, fg_color=COLORS["bg_elements"], button_color=COLORS["bg_elements"], button_hover_color=COLORS["accent_hover"], height=35, command=self.on_framing_change)
        self.framing_menu.pack(padx=10, pady=(0, 15), fill="x")

        self.layout_var = ctk.StringVar(value="Standard Crop")
        self.layout_menu = ctk.CTkSegmentedButton(self.scroll_canvas, values=["Standard Crop", "Split-Screen"], variable=self.layout_var, selected_color=COLORS["accent_neon"], selected_hover_color=COLORS["accent_hover"], unselected_color=COLORS["bg_elements"], text_color="#FFFFFF", command=self.toggle_layout_mode)
        self.layout_menu.pack(fill="x", padx=10, pady=(5, 15))

        self.box_selector_var = ctk.StringVar(value="Draw Main Box")
        self.box_selector = ctk.CTkSegmentedButton(self.scroll_canvas, values=["Draw Main Box", "Draw Bottom Box"], variable=self.box_selector_var, selected_color="#8A2BE2", command=self.set_active_box)
        
        self.aspect_var = ctk.StringVar(value="9:16 (TikTok/Shorts)")
        ctk.CTkOptionMenu(self.scroll_canvas, values=["Freeform", "16:9 (YouTube)", "9:16 (TikTok/Shorts)", "4:5 (Instagram)", "1:1 (Square)"], variable=self.aspect_var, fg_color=COLORS["bg_elements"], button_color=COLORS["bg_elements"], button_hover_color=COLORS["accent_hover"], height=35).pack(padx=10, pady=(0, 15), fill="x")

        self.add_header(self.scroll_canvas, "3. Trimming & Export Quality")
        trim_frame = ctk.CTkFrame(self.scroll_canvas, fg_color="transparent")
        trim_frame.pack(fill="x", padx=10, pady=(5, 10))
        self.start_trim = ctk.CTkEntry(trim_frame, width=130, height=35, placeholder_text="Start (Sec)", fg_color=COLORS["bg_elements"], border_color=COLORS["bg_elements"])
        self.start_trim.pack(side="left", padx=(0, 5))
        self.end_trim = ctk.CTkEntry(trim_frame, width=130, height=35, placeholder_text="End (Sec)", fg_color=COLORS["bg_elements"], border_color=COLORS["bg_elements"])
        self.end_trim.pack(side="right", padx=(5, 0))

        self.quality_var = ctk.StringVar(value="FHD (1080p)")
        ctk.CTkOptionMenu(self.scroll_canvas, values=["FHD (1080p)", "HD (720p)", "SD (480p)", "Original (No Scaling)"], variable=self.quality_var, fg_color=COLORS["bg_elements"], button_color=COLORS["bg_elements"], button_hover_color=COLORS["accent_hover"], height=35).pack(padx=10, pady=(5, 15), fill="x")

        # TAB 2: FX & AUDIO
        self.add_header(self.scroll_fx, "1. Smart Enhancements")
        self.gpu_render_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(self.scroll_fx, text="🚀 Enable GPU Render (NVIDIA/AMD/Mac)", variable=self.gpu_render_var, progress_color=COLORS["accent_neon"]).pack(padx=10, pady=(0, 15), anchor="w")
        
        self.anti_shadowban_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(self.scroll_fx, text="🛡️ Anti-Shadowban (Unique Hash & Meta-Wipe)", variable=self.anti_shadowban_var, progress_color="#10b981").pack(padx=10, pady=(0, 15), anchor="w")

        ctk.CTkLabel(self.scroll_fx, text="Fit-Video Background:", text_color="#C5C6C7", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=10, pady=(0,0))
        self.bg_style_var = ctk.StringVar(value="Black")
        ctk.CTkOptionMenu(self.scroll_fx, values=["Black", "White", "Blur", "Purple Gradient", "Dark Green Gradient", "Grey/Blue Gradient"], variable=self.bg_style_var, fg_color=COLORS["bg_elements"], button_color=COLORS["bg_elements"], button_hover_color=COLORS["accent_hover"], height=35).pack(fill="x", padx=10, pady=(5, 15))
        
        self.silence_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(self.scroll_fx, text="Auto-Cut Dead Silence", variable=self.silence_var, progress_color="#8A2BE2").pack(padx=10, pady=(0, 15), anchor="w")
        self.progress_bar_var = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(self.scroll_fx, text="⏳ Add Bottom Progress Bar", variable=self.progress_bar_var, progress_color="#f59e0b").pack(padx=10, pady=(0, 15), anchor="w")
        self.fade_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(self.scroll_fx, text="🌘 Fade Out (Last 0.5s)", variable=self.fade_var, progress_color=COLORS["accent_pink"]).pack(padx=10, pady=(0, 15), anchor="w")
        self.captions_var = ctk.BooleanVar(value=False)
        captions_switch = ctk.CTkSwitch(self.scroll_fx, text="🤖 Generate AI Captions", variable=self.captions_var, progress_color=COLORS["accent_neon"])
        captions_switch.pack(padx=10, pady=(0, 25), anchor="w")
        if not WHISPER_AVAILABLE:
            captions_switch.configure(state="disabled", text="🤖 AI Captions (Requires Whisper)")

        self.add_header(self.scroll_fx, "2. Advanced Audio Controls")
        bg_frame = ctk.CTkFrame(self.scroll_fx, fg_color="transparent")
        bg_frame.pack(fill="x", padx=10, pady=(5, 5))
        self.bg_audio_path = None
        self.bg_audio_btn = ctk.CTkButton(bg_frame, text="🎵 Import BGM", fg_color=COLORS["bg_elements"], hover_color=COLORS["accent_hover"], height=40, font=ctk.CTkFont(size=12, weight="bold"), command=self.load_bg_audio)
        self.bg_audio_btn.pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.clear_bgm_btn = ctk.CTkButton(bg_frame, text="✕", width=35, height=40, fg_color="#ef4444", hover_color="#b91c1c", command=self.clear_bgm)
        self.clear_bgm_btn.pack(side="right")
        self.bg_audio_label = ctk.CTkLabel(self.scroll_fx, text="No BGM loaded", text_color="#C5C6C7", wraplength=300)
        self.bg_audio_label.pack(padx=10, pady=(0, 15))

        self.mute_orig_var = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(self.scroll_fx, text="Mute Original Audio", variable=self.mute_orig_var, progress_color="#ef4444").pack(padx=10, pady=(0, 15), anchor="w")
        self.duck_audio_var = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(self.scroll_fx, text="Auto-Duck BGM", variable=self.duck_audio_var, progress_color=COLORS["accent_neon"]).pack(padx=10, pady=(0, 15), anchor="w")
        ctk.CTkLabel(self.scroll_fx, text="BGM Volume:", text_color="#C5C6C7", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=10, pady=(5,0))
        self.bgm_vol_var = ctk.DoubleVar(value=0.2)
        ctk.CTkSlider(self.scroll_fx, from_=0.01, to=1.0, variable=self.bgm_vol_var, progress_color=COLORS["accent_neon"], button_color="#ffffff").pack(fill="x", padx=10, pady=(0, 15))

        # TAB 3: BRANDING
        self.add_header(self.scroll_brand, "1. Watermarks")
        self.watermark_entry = ctk.CTkEntry(self.scroll_brand, placeholder_text="@MyChannel", height=35, fg_color=COLORS["bg_elements"], border_color=COLORS["bg_elements"])
        self.watermark_entry.pack(fill="x", padx=10, pady=(5, 10))
        ctk.CTkLabel(self.scroll_brand, text="Text Watermark Size:", text_color="#C5C6C7", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=10, pady=(0,0))
        self.wm_size_var = ctk.IntVar(value=64)
        ctk.CTkSlider(self.scroll_brand, from_=24, to=150, variable=self.wm_size_var, progress_color=COLORS["accent_pink"]).pack(fill="x", padx=10, pady=(0, 15))
        ctk.CTkLabel(self.scroll_brand, text="Text Transparency:", text_color="#C5C6C7", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=10, pady=(0,0))
        self.alpha_var = ctk.DoubleVar(value=0.8)
        ctk.CTkSlider(self.scroll_brand, from_=0.1, to=1.0, variable=self.alpha_var, progress_color=COLORS["accent_pink"]).pack(fill="x", padx=10, pady=(0, 20))

        logo_frame = ctk.CTkFrame(self.scroll_brand, fg_color="transparent")
        logo_frame.pack(fill="x", padx=10, pady=(5, 5))
        self.logo_btn = ctk.CTkButton(logo_frame, text="🖼️ Import Logo", fg_color=COLORS["bg_elements"], hover_color=COLORS["accent_hover"], height=40, font=ctk.CTkFont(weight="bold"), command=self.load_watermark_logo)
        self.logo_btn.pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.clear_logo_btn = ctk.CTkButton(logo_frame, text="✕", width=35, height=40, fg_color="#ef4444", hover_color="#b91c1c", command=self.clear_logo)
        self.clear_logo_btn.pack(side="right")
        self.logo_label = ctk.CTkLabel(self.scroll_brand, text="No logo loaded", text_color="#C5C6C7")
        self.logo_label.pack(padx=10, pady=(0, 10))
        
        ctk.CTkLabel(self.scroll_brand, text="Logo Size & Transparency:", text_color="#C5C6C7", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=10, pady=(0,0))
        self.logo_size_var = ctk.DoubleVar(value=0.15)
        ctk.CTkSlider(self.scroll_brand, from_=0.05, to=0.5, variable=self.logo_size_var, progress_color=COLORS["accent_neon"]).pack(fill="x", padx=10, pady=(0, 5))
        self.logo_alpha_var = ctk.DoubleVar(value=0.8)
        ctk.CTkSlider(self.scroll_brand, from_=0.1, to=1.0, variable=self.logo_alpha_var, progress_color=COLORS["accent_neon"]).pack(fill="x", padx=10, pady=(0, 25))

        self.add_header(self.scroll_brand, "2. Styling & Language")
        self.theme_var = ctk.StringVar(value="Cyberpunk Pink")
        ctk.CTkOptionMenu(self.scroll_brand, values=list(THEMES.keys()), variable=self.theme_var, fg_color=COLORS["bg_elements"], button_color=COLORS["bg_elements"], button_hover_color=COLORS["accent_hover"], height=35).pack(fill="x", padx=10, pady=(5, 10))

        style_frame = ctk.CTkFrame(self.scroll_brand, fg_color="transparent")
        style_frame.pack(fill="x", padx=10, pady=(0, 15))
        self.font_var = ctk.StringVar(value="Impact")
        ctk.CTkOptionMenu(style_frame, values=["Impact", "Arial", "Verdana", "Comic Sans MS"], variable=self.font_var, fg_color=COLORS["bg_elements"], button_color=COLORS["bg_elements"], height=35).pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.lang_var = ctk.StringVar(value="English")
        ctk.CTkOptionMenu(style_frame, values=["English", "Auto", "Spanish", "French", "Hindi"], variable=self.lang_var, fg_color=COLORS["bg_elements"], button_color=COLORS["bg_elements"], height=35).pack(side="left", expand=True, fill="x", padx=(5, 0))

        ctk.CTkLabel(self.scroll_brand, text="Subtitle Size:", text_color="#C5C6C7", font=ctk.CTkFont(size=12)).pack(anchor="w", padx=10, pady=(0,0))
        self.sub_size_var = ctk.IntVar(value=10) 
        ctk.CTkSlider(self.scroll_brand, from_=4, to=24, variable=self.sub_size_var, progress_color="#8A2BE2").pack(fill="x", padx=10, pady=(0, 15))

        preset_frame = ctk.CTkFrame(self.scroll_brand, fg_color="transparent")
        preset_frame.pack(fill="x", padx=10, pady=(20, 10))
        ctk.CTkButton(preset_frame, text="💾 Save Preset", fg_color=COLORS["bg_elements"], hover_color=COLORS["accent_hover"], command=self.save_preset).pack(side="left", expand=True, fill="x", padx=(0, 5))
        ctk.CTkButton(preset_frame, text="📂 Load Preset", fg_color=COLORS["bg_elements"], hover_color=COLORS["accent_hover"], command=self.load_preset).pack(side="left", expand=True, fill="x", padx=(5, 0))

        self.add_queue_btn = ctk.CTkButton(self.left_container, text="➕ Add to Render Queue", height=50, fg_color=COLORS["accent_neon"], hover_color=COLORS["accent_hover"], text_color="#000000", font=ctk.CTkFont(size=15, weight="bold"), state="disabled", corner_radius=8, command=self.add_to_queue)
        self.add_queue_btn.grid(row=2, column=0, sticky="ew", padx=25, pady=(15, 5))
        ctk.CTkLabel(self.left_container, text="⚡ Powered by Xevora", text_color=COLORS["accent_pink"], font=ctk.CTkFont(size=12, weight="bold")).grid(row=3, column=0, pady=(5, 20))

        # --- CENTER PANEL ---
        self.center_panel = ctk.CTkFrame(self, fg_color=COLORS["bg_main"], corner_radius=0)
        self.center_panel.grid(row=0, column=1, sticky="nsew", padx=0, pady=0)
        self.center_panel.grid_rowconfigure(0, weight=1)
        self.center_panel.grid_columnconfigure(0, weight=1)

        self.preview_container = ctk.CTkFrame(self.center_panel, fg_color=COLORS["bg_canvas"], border_color=COLORS["bg_elements"], border_width=2, corner_radius=15)
        self.preview_container.grid(row=0, column=0, sticky="nsew", padx=25, pady=(25, 10))
        self.preview_container.grid_rowconfigure(0, weight=1)
        self.preview_container.grid_columnconfigure(0, weight=1)

        self.canvas = Canvas(self.preview_container, bg=COLORS["bg_canvas"], highlightthickness=0, cursor="crosshair")
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.canvas.bind("<Configure>", self.on_canvas_resize)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)

        self.timeline_frame = ctk.CTkFrame(self.center_panel, height=70, fg_color=COLORS["bg_elements"], corner_radius=15)
        self.timeline_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 20))
        self.play_btn = ctk.CTkButton(self.timeline_frame, text="▶", width=40, height=40, fg_color=COLORS["accent_neon"], hover_color=COLORS["accent_hover"], text_color="#0B0C10", font=ctk.CTkFont(size=20), corner_radius=20, command=self.toggle_play)
        self.play_btn.pack(side="left", padx=(20, 10))
        self.time_label = ctk.CTkLabel(self.timeline_frame, text="00:00 / 00:00", font=ctk.CTkFont(family="Courier", weight="bold"), text_color="#ffffff")
        self.time_label.pack(side="left", padx=10)
        self.slider = ctk.CTkSlider(self.timeline_frame, from_=0, to=100, command=self.scrub_video, progress_color=COLORS["accent_neon"], button_color=COLORS["accent_neon"])
        self.slider.set(0)
        self.slider.pack(side="left", fill="x", expand=True, padx=20)

        # --- RIGHT PANEL ---
        self.right_panel = ctk.CTkFrame(self, width=320, corner_radius=0, fg_color=COLORS["bg_panel"])
        self.right_panel.grid(row=0, column=2, sticky="nsew", padx=0, pady=0)
        
        ctk.CTkLabel(self.right_panel, text="RENDER QUEUE", font=ctk.CTkFont(size=18, weight="bold"), text_color="#ffffff").pack(pady=(25, 20))
        self.queue_scroll = ctk.CTkScrollableFrame(self.right_panel, fg_color="transparent")
        self.queue_scroll.pack(fill="both", expand=True, padx=10, pady=5)

        self.console_btn = ctk.CTkButton(self.right_panel, text="🖥️ Open Terminal Logs", height=40, fg_color=COLORS["bg_elements"], hover_color="#1E2029", font=ctk.CTkFont(weight="bold"), corner_radius=8, command=self.open_console)
        self.console_btn.pack(fill="x", padx=20, pady=(10, 5))
        self.clear_queue_btn = ctk.CTkButton(self.right_panel, text="🗑️ Clear Entire Queue", height=35, fg_color="#ef4444", hover_color="#b91c1c", font=ctk.CTkFont(weight="bold"), corner_radius=8, command=self.clear_entire_queue)
        self.clear_queue_btn.pack(fill="x", padx=20, pady=(10, 5))

        self.progress_bar = ctk.CTkProgressBar(self.right_panel, progress_color=COLORS["accent_neon"], height=12)
        self.progress_bar.set(0)
        self.progress_label = ctk.CTkLabel(self.right_panel, text="0%", font=ctk.CTkFont(size=14, weight="bold"), text_color=COLORS["accent_neon"])

        export_frame = ctk.CTkFrame(self.right_panel, fg_color="transparent")
        export_frame.pack(fill="x", padx=20, pady=(15, 25))
        self.render_btn = ctk.CTkButton(export_frame, text="🚀 Export Magic", height=55, fg_color=COLORS["accent_pink"], hover_color="#D8006B", font=ctk.CTkFont(size=16, weight="bold"), corner_radius=10, command=self.start_render_queue)
        self.render_btn.pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.cancel_btn = ctk.CTkButton(export_frame, text="🛑", width=55, height=55, fg_color="#ef4444", hover_color="#b91c1c", font=ctk.CTkFont(size=20), corner_radius=10, state="disabled", command=self.cancel_render)
        self.cancel_btn.pack(side="right")

    def add_header(self, parent_frame, text):
        ctk.CTkLabel(parent_frame, text=text, text_color="#8A929E", font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=10, pady=(15, 5))

    def update_canvas_placeholder(self):
        if self.placeholder_text_id:
            self.canvas.delete(self.placeholder_text_id)
        if self.current_frame_image:
            self.preview_container.configure(border_color=COLORS["accent_neon"])
            return 
        self.preview_container.configure(border_color=COLORS["bg_elements"])
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w > 10 and h > 10:
            self.placeholder_text_id = self.canvas.create_text(w/2, h/2, text="✨\nCANVAS READY\n\nImport a video to begin", fill="#45A29E", font=("Helvetica", 18, "bold"), justify="center", tags="placeholder")

    def on_framing_change(self, value):
        if value == "Fit Full (No Crop)":
            if self.rect1: self.canvas.delete(self.rect1)
            if self.rect2: self.canvas.delete(self.rect2)
            self.rect1 = self.rect2 = None
            self.layout_menu.configure(state="disabled")
            self.box_selector.pack_forget()
        else:
            self.layout_menu.configure(state="normal")
            if self.layout_var.get() == "Split-Screen":
                self.box_selector.pack(fill="x", padx=10, pady=5, after=self.layout_menu)

    def load_bg_audio(self):
        filepath = filedialog.askopenfilename(filetypes=[("Audio Files", "*.mp3 *.wav *.aac *.m4a")])
        if filepath:
            self.bg_audio_path = filepath
            self.bg_audio_label.configure(text=os.path.basename(filepath))
            self.bg_audio_btn.configure(text="🎵 Change BGM")

    def clear_bgm(self):
        self.bg_audio_path = None
        self.bg_audio_label.configure(text="No BGM loaded")
        self.bg_audio_btn.configure(text="🎵 Import BGM")
        
    def load_watermark_logo(self):
        filepath = filedialog.askopenfilename(filetypes=[("PNG Image", "*.png")])
        if filepath:
            self.logo_path = filepath
            self.logo_label.configure(text=os.path.basename(filepath))
            self.logo_btn.configure(text="🖼️ Change Logo")

    def clear_logo(self):
        self.logo_path = None
        self.logo_label.configure(text="No logo loaded")
        self.logo_btn.configure(text="🖼️ Import Logo")

    def save_preset(self):
        data = {
            "watermark": self.watermark_entry.get(),
            "wm_size": self.wm_size_var.get(),
            "wm_alpha": self.alpha_var.get(),
            "logo_path": self.logo_path,
            "logo_size": self.logo_size_var.get(),
            "logo_alpha": self.logo_alpha_var.get(),
            "theme": self.theme_var.get(),
            "font": self.font_var.get(),
            "lang": self.lang_var.get(),
            "sub_size": self.sub_size_var.get()
        }
        with open(os.path.join(self.export_dir, "vertex_preset.json"), "w") as f:
            json.dump(data, f)
        messagebox.showinfo("Saved", "Brand preset saved successfully!")

    def load_preset(self):
        path = os.path.join(self.export_dir, "vertex_preset.json")
        if os.path.exists(path):
            with open(path, "r") as f:
                data = json.load(f)
            self.watermark_entry.delete(0, "end")
            self.watermark_entry.insert(0, data.get("watermark", ""))
            self.wm_size_var.set(data.get("wm_size", 64))
            self.alpha_var.set(data.get("wm_alpha", 0.8))
            logo = data.get("logo_path")
            if logo and os.path.exists(logo):
                self.logo_path = logo
                self.logo_label.configure(text=os.path.basename(logo))
                self.logo_btn.configure(text="🖼️ Change Logo")
            self.logo_size_var.set(data.get("logo_size", 0.15))
            self.logo_alpha_var.set(data.get("logo_alpha", 0.8))
            self.theme_var.set(data.get("theme", "Cyberpunk Pink"))
            self.font_var.set(data.get("font", "Impact"))
            self.lang_var.set(data.get("lang", "English"))
            self.sub_size_var.set(data.get("sub_size", 10))
            messagebox.showinfo("Loaded", "Brand preset loaded successfully!")
        else:
            messagebox.showwarning("Not Found", "No saved preset found.")

    def open_console(self):
        if self.console_window is None or not self.console_window.winfo_exists():
            self.console_window = ctk.CTkToplevel(self)
            self.console_window.title("Render Terminal Logs")
            self.console_window.geometry("800x500")
            self.console_window.attributes("-topmost", True) 
            self.console_textbox = ctk.CTkTextbox(self.console_window, font=ctk.CTkFont(family="Courier", size=12), fg_color="#000000", text_color=COLORS["accent_neon"])
            self.console_textbox.pack(fill="both", expand=True, padx=10, pady=10)
            self.console_textbox.insert("end", "--- LIVE RENDER TERMINAL INITIALIZED ---\n\n")
        else:
            self.console_window.focus()

    def update_progress_ui(self, pct):
        self.progress_bar.set(pct)
        self.progress_label.configure(text=f"{int(pct * 100)}%")

    def toggle_layout_mode(self, value):
        if value == "Split-Screen":
            self.box_selector.pack(fill="x", padx=10, pady=5, after=self.layout_menu)
        else:
            self.box_selector.pack_forget()
            if self.rect2: 
                self.canvas.delete(self.rect2)
                self.rect2 = None
            self.active_box = 1

    def set_active_box(self, value):
        self.active_box = 1 if "Main" in value else 2

    def load_video(self):
        filepaths = filedialog.askopenfilenames(filetypes=[("Video", "*.mp4 *.mkv *.avi *.mov *.webm")])
        if not filepaths: return
        for path in filepaths:
            cap = cv2.VideoCapture(path)
            orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            cap.release()

            framing_mode = self.framing_var.get()
            is_cropping = framing_mode != "Fit Full (No Crop)"
            final_box1 = {"x": 0, "y": 0, "w": orig_w, "h": orig_h}

            if is_cropping and orig_h > 0 and orig_w > 0:
                mode = self.aspect_var.get()
                if "9:16" in mode: t_w, t_h = 1080, 1920
                elif "16:9" in mode: t_w, t_h = 1920, 1080
                elif "4:5" in mode: t_w, t_h = 1080, 1350
                elif "1:1" in mode: t_w, t_h = 1080, 1080
                else: t_w, t_h = orig_w, orig_h
                
                target_ratio = t_w / t_h
                vid_ratio = orig_w / orig_h
                
                if vid_ratio > target_ratio:
                    new_w = int(orig_h * target_ratio)
                    new_w = new_w - (new_w % 2) 
                    final_box1 = {"x": (orig_w - new_w) // 2, "y": 0, "w": new_w, "h": orig_h}
                else:
                    new_h = int(orig_w / target_ratio)
                    new_h = new_h - (new_h % 2)
                    final_box1 = {"x": 0, "y": (orig_h - new_h) // 2, "w": orig_w, "h": new_h}

            job = {
                "file": path,
                "filename": os.path.basename(path),
                "layout": self.layout_var.get(),
                "framing": framing_mode,
                "is_cropping": is_cropping,
                "box1": final_box1,
                "box2": self.box2_coords.copy() if self.layout_var.get() == "Split-Screen" else None,
                "bg_style": self.bg_style_var.get(),
                "quality": self.quality_var.get(),
                "gpu_render": self.gpu_render_var.get(),
                "anti_shadowban": self.anti_shadowban_var.get(),
                "orig_w": orig_w, 
                "orig_h": orig_h,
                "remove_silence": self.silence_var.get(),
                "progress_bar": self.progress_bar_var.get(),
                "fade_out": self.fade_var.get(), 
                "ai_captions": self.captions_var.get(),
                "sub_lang": self.lang_var.get(),
                "watermark": self.watermark_entry.get(),
                "wm_size": self.wm_size_var.get(), 
                "wm_alpha": self.alpha_var.get(),
                "logo_path": self.logo_path,
                "logo_size": self.logo_size_var.get(),
                "logo_alpha": self.logo_alpha_var.get(),
                "sub_size": self.sub_size_var.get(),
                "theme": self.theme_var.get(),
                "font": self.font_var.get(),
                "aspect": self.aspect_var.get(),
                "start": self.start_trim.get(),
                "end": self.end_trim.get(),
                "bg_audio": self.bg_audio_path,
                "mute_orig": self.mute_orig_var.get(),
                "ducking": self.duck_audio_var.get(),
                "bgm_vol": self.bgm_vol_var.get(),
            }
            self.render_queue.append(job)

        self.update_queue_ui()
        self.load_video_from_path(filepaths[0])

    def load_video_from_path(self, filepath):
        if self.is_playing: self.toggle_play()
        if self.cap: self.cap.release()
        
        self.current_video_path = filepath
        self.cap = cv2.VideoCapture(filepath)
        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.orig_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.orig_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.file_label.configure(text=os.path.basename(filepath))
        self.slider.configure(to=max(1, self.total_frames - 1))
        self.slider.set(0)
        self.add_queue_btn.configure(state="normal")
        self.read_frame(0)

    def scrub_video(self, value):
        if self.is_playing: self.toggle_play()
        if self.cap:
            frame_idx = int(value)
            self.read_frame(frame_idx, seek=True)
            current_sec = frame_idx / self.fps
            total_sec = self.total_frames / self.fps
            self.time_label.configure(text=f"{int(current_sec//60):02d}:{int(current_sec%60):02d} / {int(total_sec//60):02d}:{int(total_sec%60):02d}")

    def read_frame(self, frame_idx, seek=True):
        if not self.cap: return False
        if seek: self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = self.cap.read()
        if ret:
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.current_frame_image = Image.fromarray(frame_rgb)
            self.draw_image_on_canvas()
            return True
        return False

    def toggle_play(self):
        if not self.cap: return
        self.is_playing = not self.is_playing
        if self.is_playing:
            self.play_btn.configure(text="⏸")
            self.play_loop()
        else:
            self.play_btn.configure(text="▶")
            if self.play_job:
                self.after_cancel(self.play_job)
                self.play_job = None

    def play_loop(self):
        if not self.is_playing or not self.cap: return
        current_frame = int(self.cap.get(cv2.CAP_PROP_POS_FRAMES))
        if current_frame >= self.total_frames - 1:
            self.toggle_play() 
            return
        ret = self.read_frame(current_frame, seek=False)
        if ret:
            self.slider.set(current_frame + 1)
            current_sec = (current_frame + 1) / self.fps
            total_sec = self.total_frames / self.fps
            self.time_label.configure(text=f"{int(current_sec//60):02d}:{int(current_sec%60):02d} / {int(total_sec//60):02d}:{int(total_sec%60):02d}")
            delay = int(1000 / self.fps) if self.fps > 0 else 33
            self.play_job = self.after(delay, self.play_loop)

    def draw_image_on_canvas(self):
        if not self.current_frame_image: return
        self.update_canvas_placeholder() 
        canvas_w, canvas_h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if canvas_w < 10 or canvas_h < 10: return
        self.ratio = min(canvas_w / self.orig_w, canvas_h / self.orig_h)
        disp_w, disp_h = int(self.orig_w * self.ratio), int(self.orig_h * self.ratio)
        img_resized = self.current_frame_image.resize((disp_w, disp_h), Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(img_resized)
        self.img_offset_x, self.img_offset_y = (canvas_w - disp_w) // 2, (canvas_h - disp_h) // 2
        self.canvas.delete("image") 
        self.canvas.create_image(self.img_offset_x, self.img_offset_y, anchor="nw", image=self.photo, tags="image")
        if self.rect1: self.canvas.tag_raise(self.rect1)
        if self.rect2: self.canvas.tag_raise(self.rect2)

    def on_canvas_resize(self, event):
        if self.current_frame_image: self.draw_image_on_canvas()
        else: self.update_canvas_placeholder()

    def on_press(self, event):
        if self.framing_var.get() == "Fit Full (No Crop)": return 
        self.start_x, self.start_y = event.x, event.y
        color = COLORS["accent_neon"] if self.active_box == 1 else "#8A2BE2"
        if self.active_box == 1:
            if self.rect1: self.canvas.delete(self.rect1)
            self.rect1 = self.canvas.create_rectangle(self.start_x, self.start_y, self.start_x, self.start_y, outline=color, width=4)
        else:
            if self.rect2: self.canvas.delete(self.rect2)
            self.rect2 = self.canvas.create_rectangle(self.start_x, self.start_y, self.start_x, self.start_y, outline=color, width=4)

    def on_drag(self, event):
        if self.framing_var.get() == "Fit Full (No Crop)": return 
        cur_x, cur_y = event.x, event.y
        rect = self.rect1 if self.active_box == 1 else self.rect2
        if not rect: return
        self.canvas.coords(rect, self.start_x, self.start_y, cur_x, cur_y)
        self.calculate_real_coords(cur_x, cur_y)

    def calculate_real_coords(self, cur_x, cur_y):
        disp_w, disp_h = self.orig_w * self.ratio, self.orig_h * self.ratio
        x1 = max(self.img_offset_x, min(self.start_x, cur_x))
        y1 = max(self.img_offset_y, min(self.start_y, cur_y))
        x2 = max(self.img_offset_x, min(max(self.start_x, cur_x), self.img_offset_x + disp_w))
        y2 = max(self.img_offset_y, min(max(self.start_y, cur_y), self.img_offset_y + disp_h))
        rx, ry = int((x1 - self.img_offset_x) / self.ratio), int((y1 - self.img_offset_y) / self.ratio)
        rw, rh = int((x2 - x1) / self.ratio), int((y2 - y1) / self.ratio)
        if rx + rw > self.orig_w: rw = self.orig_w - rx
        if ry + rh > self.orig_h: rh = self.orig_h - ry
        rw, rh = rw - (rw % 2), rh - (rh % 2)
        rx, ry = rx - (rx % 2), ry - (ry % 2)
        if self.active_box == 1: self.box1_coords = {"x": rx, "y": ry, "w": rw, "h": rh}
        else: self.box2_coords = {"x": rx, "y": ry, "w": rw, "h": rh}

    def add_to_queue(self):
        framing_mode = self.framing_var.get()
        is_cropping = framing_mode != "Fit Full (No Crop)"
        final_box1 = self.box1_coords.copy()

        if is_cropping and (not self.rect1 or final_box1["w"] <= 0):
            if self.orig_h > 0 and self.orig_w > 0:
                mode = self.aspect_var.get()
                if "9:16" in mode: t_w, t_h = 1080, 1920
                elif "16:9" in mode: t_w, t_h = 1920, 1080
                elif "4:5" in mode: t_w, t_h = 1080, 1350
                elif "1:1" in mode: t_w, t_h = 1080, 1080
                else: t_w, t_h = self.orig_w, self.orig_h
                
                target_ratio = t_w / t_h
                vid_ratio = self.orig_w / self.orig_h
                
                if vid_ratio > target_ratio:
                    new_w = int(self.orig_h * target_ratio)
                    new_w = new_w - (new_w % 2) 
                    final_box1 = {"x": (self.orig_w - new_w) // 2, "y": 0, "w": new_w, "h": self.orig_h}
                else:
                    new_h = int(self.orig_w / target_ratio)
                    new_h = new_h - (new_h % 2)
                    final_box1 = {"x": 0, "y": (self.orig_h - new_h) // 2, "w": self.orig_w, "h": new_h}
            else:
                is_cropping = False

        job = {
            "file": self.current_video_path,
            "filename": os.path.basename(self.current_video_path),
            "layout": self.layout_var.get(),
            "framing": framing_mode,
            "is_cropping": is_cropping,
            "box1": final_box1,
            "box2": self.box2_coords.copy() if self.layout_var.get() == "Split-Screen" else None,
            "bg_style": self.bg_style_var.get(),
            "quality": self.quality_var.get(),
            "gpu_render": self.gpu_render_var.get(),
            "anti_shadowban": self.anti_shadowban_var.get(),
            "orig_w": self.orig_w, 
            "orig_h": self.orig_h,
            "fallback_fps": self.fps,
            "fallback_total_frames": self.total_frames,
            "remove_silence": self.silence_var.get(),
            "progress_bar": self.progress_bar_var.get(),
            "fade_out": self.fade_var.get(), 
            "ai_captions": self.captions_var.get(),
            "sub_lang": self.lang_var.get(),
            "watermark": self.watermark_entry.get(),
            "wm_size": self.wm_size_var.get(), 
            "wm_alpha": self.alpha_var.get(),
            "logo_path": self.logo_path,
            "logo_size": self.logo_size_var.get(),
            "logo_alpha": self.logo_alpha_var.get(),
            "sub_size": self.sub_size_var.get(),
            "theme": self.theme_var.get(),
            "font": self.font_var.get(),
            "aspect": self.aspect_var.get(),
            "start": self.start_trim.get(),
            "end": self.end_trim.get(),
            "bg_audio": self.bg_audio_path,
            "mute_orig": self.mute_orig_var.get(),
            "ducking": self.duck_audio_var.get(),
            "bgm_vol": self.bgm_vol_var.get(),
        }
        self.render_queue.append(job)
        self.update_queue_ui()
        if self.rect1: self.canvas.delete(self.rect1)
        if self.rect2: self.canvas.delete(self.rect2)
        self.rect1 = self.rect2 = None

    def update_queue_ui(self):
        for widget in self.queue_scroll.winfo_children(): widget.destroy()
        for i, job in enumerate(self.render_queue):
            frame = ctk.CTkFrame(self.queue_scroll, fg_color=COLORS["bg_elements"], corner_radius=10)
            frame.pack(fill="x", pady=5, padx=5)
            btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
            btn_frame.pack(side="right", padx=5, pady=10)
            ctk.CTkButton(btn_frame, text="✕", width=30, fg_color="#ef4444", hover_color="#b91c1c", command=lambda idx=i: self.remove_from_queue(idx)).pack(side="right")
            short_name = job['filename'][:12] + "..." if len(job['filename']) > 12 else job['filename']
            title = f"🎬 {i+1}. {short_name} | {job['framing']}"
            title_btn = ctk.CTkButton(frame, text=title, font=ctk.CTkFont(size=11, weight="bold"), fg_color="transparent", text_color="#FFFFFF", hover_color=COLORS["bg_panel"], anchor="w", command=lambda p=job['file']: self.load_video_from_path(p))
            title_btn.pack(side="left", padx=5, pady=10, fill="x", expand=True)

    def remove_from_queue(self, idx):
        self.render_queue.pop(idx)
        self.update_queue_ui()

    def clear_entire_queue(self):
        if not self.render_queue: return
        self.render_queue.clear()
        self.update_queue_ui()

    def cancel_render(self):
        self.engine.cancel_render()
        self.render_btn.configure(text="🚀 Export Magic", state="normal")
        self.cancel_btn.configure(state="disabled")

    def start_render_queue(self):
        if not self.render_queue: return
        self.render_btn.configure(text="Processing...", state="disabled")
        self.cancel_btn.configure(state="normal")
        
        self.progress_bar.pack(fill="x", padx=20, pady=(10, 0), before=self.render_btn.master)
        self.progress_label.pack(pady=(5, 10), before=self.render_btn.master)
        self.progress_bar.set(0)
        self.progress_label.configure(text="0%")
        self.open_console() 
        
        # --- UI Callbacks passed to Engine ---
        callbacks = {
            'on_status': lambda text: self.after(0, lambda: self.render_btn.configure(text=text)),
            'on_progress': lambda pct: self.after(0, lambda: self.update_progress_ui(pct)),
            'on_complete': lambda: self.after(0, self._on_render_complete),
            'on_error': lambda msg: self.after(0, lambda: messagebox.showerror("Render Failed", msg))
        }
        
        self.engine.start_render(self.render_queue, callbacks)

    def _on_render_complete(self):
        self.render_btn.configure(text="🚀 Export Magic", state="normal")
        self.cancel_btn.configure(state="disabled")
        self.render_queue.clear()
        self.update_queue_ui()
        self.progress_bar.pack_forget()
        self.progress_label.pack_forget()
        messagebox.showinfo("Success", "Render queue finished! Check the terminal for full logs.")
        os.startfile(self.export_dir)