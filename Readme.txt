# Vertex Pro 🎬
**The 100% Offline, Anti-Shadowban Video Automation Engine.**

## 🚀 What is Vertex?
Most AI video clipping tools are just thin wrappers around cloud APIs that charge you $30/month, require constant internet access, and own your unedited footage. 

**Vertex Pro is the exact opposite.** Built as a heavy-duty, completely local desktop application, Vertex puts a fully autonomous rendering pipeline on your machine. It utilizes Python, FFmpeg, and local Whisper AI to completely automate the tedious parts of short-form content creation—cropping, captioning, and audio-mixing—without ever sending a single byte of your data to a server.

## 🔥 The Core Engine

### 🛡️ The Anti-Shadowban Bypass
Social media algorithms (TikTok, Reels, Shorts) use perceptual hashing to instantly shadowban re-uploaded or mass-produced clips. Vertex includes a custom engine that alters the mathematical signature of every export without ruining the viewer experience by applying:
* **Micro-Zooms:** A randomized 1.01x to 1.04x zoom to shift pixel coordinates.
* **Color Offsets:** Microscopic brightness and saturation shifts invisible to the human eye.
* **Metadata Wipes:** Complete stripping of original device/camera metadata.
* **Result:** A mathematically unique MD5 hash for every single render.

### 🧠 100% Local AI Captions
Integrated with OpenAI's Whisper model, Vertex transcribes audio locally. It includes a custom data pipeline bypass that reads raw mathematical audio data (NumPy arrays) directly in memory, bypassing standard hardcoded FFmpeg constraints for lightning-fast, crash-free subtitle generation.

### ⚙️ Multi-Threaded Rendering Pipeline
The UI will never freeze. Vertex isolates the heavy FFmpeg `subprocess` rendering loops into background threads, providing real-time progress bar updates to the frontend via custom callback functions.

## 🧰 Key Features
* **Smart Layouts:** Choose between Standard Crop, Fill Screen, or automated Dual-Box Split-Screens.
* **Audio Ducking:** Automatically lowers background music volume when someone is speaking.
* **Hardware Acceleration:** Smart GPU encoding fallback (NVENC/AMF/VideoToolbox) based on your system hardware.
* **Brand Presets:** Save and load custom font styles, hex-code subtitle colors, watermarks, and PNG logos.
* **Silence Cutting:** Automatically trims dead air and awkward pauses using audio threshold detection.

## 🛠️ Tech Stack
* **Frontend:** `customtkinter`, `Pillow`
* **Video Processing:** `ffmpeg` (via dynamic `imageio-ffmpeg` wrapping), `opencv-python`
* **AI Engine:** `openai-whisper`, `numpy`
* **Architecture:** Python `threading`, `subprocess`, Object-Oriented MVC separation.

## 💻 Installation & Usage

**1. Clone the repository**
```bash
git clone [https://github.com/YourUsername/Vertex-Pro.git](https://github.com/YourUsername/Vertex-Pro.git)
cd Vertex-Pro

Install dependencies: pip install -r requirements.txt
Run the Engine: python main.py

🧠 Behind the Build
This engine was built to solve a massive friction point in the creator economy: the reliance on expensive,
 cloud-based SaaS tools for simple repetitive video tasks. 
Vertex brings the power of an automated content factory back down to the local machine, 
giving creators total privacy, zero latency, and absolute control over their rendering pipeline.