class LiveTranslator {
    constructor() {
        this.socket = null;
        this.mediaRecorder = null;
        this.meetingId = 'mtg_' + Math.random().toString(36).substr(2, 9);
        this.isRecording = false;

        // UI Elements
        this.startBtn = document.getElementById('start-btn');
        this.stopBtn = document.getElementById('stop-btn');
        this.subtitleContainer = document.getElementById('subtitle-container');
        this.statusIndicator = document.getElementById('status-indicator');
        this.statusText = this.statusIndicator.querySelector('.status-text');
        this.targetLangSelect = document.getElementById('target-lang');
        this.platformSelect = document.getElementById('platform-select');
        this.latencyDisplay = document.getElementById('latency-val');
        this.voiceToggle = document.getElementById('voice-output-toggle');
        this.exportDocxBtn = document.querySelector('button .fa-file-word').parentElement;
        this.engineSelect = document.getElementById('engine-select');
        this.overlayToggle = document.getElementById('overlay-toggle');
        this.floatingOverlay = document.getElementById('floating-overlay');
        this.overlayText = document.getElementById('overlay-text-container');
        this.overlayClose = document.getElementById('overlay-close');
        this.themeToggle = document.getElementById('theme-toggle');

        this.transcript = [];
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;

        this.init();
    }

    init() {
        this.startBtn.addEventListener('click', () => this.startStreaming());
        this.stopBtn.addEventListener('click', () => this.stopStreaming());
        this.targetLangSelect.addEventListener('change', () => this.updateLanguage());
        this.voiceToggle.addEventListener('change', () => this.updateVoiceOutput());
        this.engineSelect.addEventListener('change', () => this.updateEngine());
        this.overlayToggle.addEventListener('click', () => this.toggleOverlay());
        this.overlayClose.addEventListener('click', () => this.toggleOverlay(false));
        this.exportDocxBtn.addEventListener('click', () => this.exportTranscript('docx'));
        if (this.themeToggle) {
            this.themeToggle.addEventListener('click', () => this.toggleTheme());
        }

        this.initDraggable();
    }

    toggleTheme() {
        document.body.classList.toggle('light-mode');
        const icon = this.themeToggle.querySelector('i');
        if (document.body.classList.contains('light-mode')) {
            icon.classList.replace('fa-moon', 'fa-sun');
        } else {
            icon.classList.replace('fa-sun', 'fa-moon');
        }
    }

    initDraggable() {
        let pos1 = 0, pos2 = 0, pos3 = 0, pos4 = 0;
        const dragElement = this.floatingOverlay;

        dragElement.onmousedown = (e) => {
            e.preventDefault();
            pos3 = e.clientX;
            pos4 = e.clientY;
            document.onmouseup = () => {
                document.onmouseup = null;
                document.onmousemove = null;
            };
            document.onmousemove = (e) => {
                e.preventDefault();
                pos1 = pos3 - e.clientX;
                pos2 = pos4 - e.clientY;
                pos3 = e.clientX;
                pos4 = e.clientY;
                dragElement.style.top = (dragElement.offsetTop - pos2) + "px";
                dragElement.style.left = (dragElement.offsetLeft - pos1) + "px";
                dragElement.style.bottom = "auto";
                dragElement.style.transform = "none";
            };
        };
    }

    getWebSocketUrl() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        return `${protocol}//${window.location.host}/ws/meeting/${this.meetingId}/`;
    }

    updateLanguage() {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                command: 'set_language',
                language: this.targetLangSelect.value
            }));
        }
    }

    updateVoiceOutput() {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                command: 'toggle_voice',
                enabled: this.voiceToggle.checked
            }));
        }
    }

    updateEngine() {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                command: 'set_engine',
                engine: this.engineSelect.value
            }));
        }
        document.getElementById('current-engine-display').textContent = this.engineSelect.options[this.engineSelect.selectedIndex].text.split(' ')[0];
    }

    toggleOverlay(force) {
        const show = force !== undefined ? force : this.floatingOverlay.style.display === 'none';
        this.floatingOverlay.style.display = show ? 'block' : 'none';
    }

    async startStreaming() {
        try {
            // Updated to handle system audio capture correctly
            const stream = await navigator.mediaDevices.getDisplayMedia({
                video: true,
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    sampleRate: 44100
                }
            });

            // Filter to only audio tracks
            const audioStream = new MediaStream(stream.getAudioTracks());

            if (audioStream.getAudioTracks().length === 0) {
                alert("No audio track found. Please ensure 'Share audio' is checked when sharing your screen/tab.");
                stream.getTracks().forEach(t => t.stop());
                return;
            }

            this.socket = new WebSocket(this.getWebSocketUrl());

            this.socket.onopen = () => {
                console.log("WebSocket connected");
                this.reconnectAttempts = 0;
                this.updateLanguage();
                this.updateEngine();
                if (!this.isRecording) this.startRecording(audioStream);
            };

            this.socket.onmessage = (event) => {
                const data = JSON.parse(event.data);
                if (data.type === 'translation') {
                    this.appendSubtitle(data);
                    this.overlayText.textContent = data.translated_text;
                    if (data.audio_data) {
                        this.playAudio(data.audio_data);
                    }
                } else if (data.error) {
                    console.error("Meeting Translation Error:", data.error);
                    // Show error in subtitle container as a system message
                    const errEntry = document.createElement('div');
                    errEntry.style.color = '#ef4444';
                    errEntry.style.fontSize = '0.8rem';
                    errEntry.style.margin = '10px 0';
                    errEntry.textContent = `⚠️ System: ${data.error}`;
                    this.subtitleContainer.appendChild(errEntry);
                }
            };

            this.socket.onclose = () => {
                console.log("WebSocket disconnected");
                if (this.isRecording && this.reconnectAttempts < this.maxReconnectAttempts) {
                    this.reconnectAttempts++;
                    setTimeout(() => this.startStreaming(), 2000);
                } else if (this.isRecording) {
                    this.stopStreaming();
                }
            };

        } catch (err) {
            console.error("Capture Error:", err);
            alert("Could not start capture. Ensure you are using a modern browser and allow screen sharing with audio.");
        }
    }

    startRecording(stream) {
        this.mediaRecorder = new MediaRecorder(stream, { mimeType: 'audio/webm;codecs=opus' });

        this.mediaRecorder.ondataavailable = (event) => {
            if (event.data.size > 0 && this.socket.readyState === WebSocket.OPEN) {
                this.socket.send(event.data);
            }
        };

        this.mediaRecorder.start(500); // Send chunks every 500ms for real-time feel

        this.isRecording = true;
        this.startBtn.disabled = true;
        this.stopBtn.disabled = false;
        this.statusIndicator.classList.replace('inactive', 'active');
        this.statusText.textContent = 'Live • Capturing';
        this.subtitleContainer.innerHTML = '';
    }

    stopStreaming() {
        if (this.mediaRecorder) {
            this.mediaRecorder.stop();
            this.mediaRecorder.stream.getTracks().forEach(track => track.stop());
        }
        if (this.socket) {
            this.socket.close();
        }
        this.isRecording = false;
        this.startBtn.disabled = false;
        this.stopBtn.disabled = true;
        this.statusIndicator.classList.replace('active', 'inactive');
        this.statusText.textContent = 'Disconnected';
    }

    appendSubtitle(data) {
        const entry = document.createElement('div');
        entry.className = 'subtitle-entry';
        entry.innerHTML = `
            <div class="speaker-label">${data.speaker || 'Speaker'}</div>
            <span class="original-text">${data.original_text}</span>
            <span class="translated-text">${data.translated_text}</span>
        `;
        this.subtitleContainer.appendChild(entry);
        this.subtitleContainer.scrollTop = this.subtitleContainer.scrollHeight;

        // Add to transcript for export
        this.transcript.push(`${data.speaker || 'Speaker'}: ${data.translated_text}`);

        // Calculate and show mock latency
        const sentTime = new Date(data.timestamp).getTime();
        const now = new Date().getTime();
        const latency = now - sentTime;
        this.latencyDisplay.textContent = `${latency}ms`;
    }

    exportTranscript(format) {
        if (this.transcript.length === 0) {
            alert("No transcript available to export.");
            return;
        }

        const text = this.transcript.join('\n');
        fetch(`/export/${format}/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': this.getCookie('csrftoken')
            },
            body: JSON.stringify({ text: text })
        })
            .then(response => response.blob())
            .then(blob => {
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `meeting_transcript.${format}`;
                document.body.appendChild(a);
                a.click();
                window.URL.revokeObjectURL(url);
            })
            .catch(err => console.error("Export error:", err));
    }

    getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    playAudio(base64Data) {
        const audio = new Audio('data:audio/mp3;base64,' + base64Data);
        audio.play().catch(e => console.error("Audio playback error:", e));
    }
}

// Initialize on load
document.addEventListener('DOMContentLoaded', () => {
    window.liveTranslator = new LiveTranslator();
});
