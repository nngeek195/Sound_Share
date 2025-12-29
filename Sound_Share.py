import gevent.monkey
gevent.monkey.patch_all()

import socket
import qrcode
import pyaudio
import threading
import tkinter as tk
import subprocess
from PIL import ImageTk, Image
from flask import Flask, render_template_string
from flask_socketio import SocketIO

# --- CONFIGURATION ---
CHUNK = 1024
FORMAT = pyaudio.paInt16
CHANNELS = 2
RATE = 44100
PORT = 5000

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='gevent')

# --- PROFESSIONAL WEB PAGE ---
HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Rexod Audio</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.0.1/socket.io.js"></script>
    <style>
        body { font-family: sans-serif; background: #0f172a; color: white; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
        .card { text-align: center; background: #1e293b; padding: 40px; border-radius: 20px; box-shadow: 0 10px 30px rgba(0,0,0,0.5); width: 80%; }
        .btn { background: #3b82f6; color: white; border: none; padding: 20px; border-radius: 10px; font-weight: bold; width: 100%; cursor: pointer; }
        .active { color: #10b981; margin-top: 20px; font-weight: bold; }
    </style>
</head>
<body>
    <div class="card">
        <h1>Rexod Stream</h1>
        <p>Real-time Laptop Audio</p>
        <button class="btn" id="start">CONNECT AUDIO</button>
        <div id="status"></div>
    </div>
    <script>
        const socket = io();
        let audioCtx;
        let nextStart = 0;
        document.getElementById('start').onclick = () => {
            audioCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 44100 });
            document.getElementById('start').style.display = 'none';
            document.getElementById('status').innerHTML = "<p class='active'>● LIVE STREAMING</p>";
        };
        socket.on('audio_data', (data) => {
            if (!audioCtx) return;
            const int16Array = new Int16Array(data);
            const float32Array = new Float32Array(int16Array.length);
            for (let i = 0; i < int16Array.length; i++) float32Array[i] = int16Array[i] / 32768.0;
            const buffer = audioCtx.createBuffer(2, float32Array.length / 2, 44100);
            buffer.getChannelData(0).set(float32Array.filter((_, i) => i % 2 === 0));
            buffer.getChannelData(1).set(float32Array.filter((_, i) => i % 2 !== 0));
            const source = audioCtx.createBufferSource();
            source.buffer = buffer;
            source.connect(audioCtx.destination);
            if (nextStart < audioCtx.currentTime) nextStart = audioCtx.currentTime + 0.05;
            source.start(nextStart);
            nextStart += buffer.duration;
        });
    </script>
</body>
</html>
"""

# --- AUDIO LOGIC ---
def stream_audio():
    p = pyaudio.PyAudio()
    device_index = None
    
    # Manually search for WASAPI Loopback device
    print("[*] Scanning for WASAPI Loopback devices...")
    for i in range(p.get_device_count()):
        info = p.get_device_info_by_index(i)
        # We look for the default output device used as a loopback
        if "loopback" in info['name'].lower() or "stereo mix" in info['name'].lower():
            device_index = i
            print(f"[+] Using Device: {info['name']}")
            break
            
    if device_index is None:
        print("[!] No loopback found. Using default input.")
        device_index = p.get_default_input_device_info()['index']

    try:
        stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE,
                        input=True, input_device_index=device_index,
                        frames_per_buffer=CHUNK)
        while True:
            data = stream.read(CHUNK, exception_on_overflow=False)
            socketio.emit('audio_data', data)
    except Exception as e:
        print(f"[!] Audio Error: {e}")

# --- NETWORK & FIREWALL ---
def get_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 1))
        ip = s.getsockname()[0]
    except: ip = '127.0.0.1'
    finally: s.close()
    return ip

def open_firewall_port(port):
    """Attempt to open port 5000 in Windows Firewall automatically."""
    try:
        cmd = f'netsh advfirewall firewall add rule name="RexodAudio" dir=in action=allow protocol=TCP localport={port}'
        subprocess.run(cmd, shell=True, check=True, capture_output=True)
        print(f"[+] Firewall rule added for port {port}")
    except:
        print("[!] Could not add firewall rule automatically. Please run as Admin or add manually.")

# --- GUI ---
def show_qr(url):
    root = tk.Tk()
    root.title("Niranga Sound Share")
    qr = qrcode.QRCode(box_size=10, border=2)
    qr.add_data(url)
    img = ImageTk.PhotoImage(qr.make_image(fill_color="black", back_color="white"))
    tk.Label(root, text="Scan with Mobile", font=("Arial", 14)).pack(pady=10)
    label = tk.Label(root, image=img); label.image = img; label.pack()
    tk.Label(root, text=url, fg="blue").pack(pady=10)
    root.mainloop()

@app.route('/')
def index(): return render_template_string(HTML_PAGE)

if __name__ == '__main__':
    open_firewall_port(PORT)
    ip = get_ip()
    url = f"http://{ip}:{PORT}"
    
    threading.Thread(target=stream_audio, daemon=True).start()
    threading.Thread(target=lambda: socketio.run(app, host='0.0.0.0', port=PORT, log_output=False), daemon=True).start()
    
    print(f"[*] Server listening on {url}")
    show_qr(url)