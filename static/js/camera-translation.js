// Real-Time Camera Translation
// Connects to ws/camera/, captures frames, overlays translated text on canvas

class CameraTranslator {
    constructor() {
        this.video = document.getElementById('cameraVideo');
        this.canvas = document.getElementById('overlayCanvas');
        this.ctx = this.canvas ? this.canvas.getContext('2d') : null;
        this.langSelect = document.getElementById('camTargetLang');
        this.statusBadge = document.getElementById('camStatus');
        this.log = document.getElementById('cameraLog');

        this.ws = null;
        this.stream = null;
        this.captureLoop = null;
        this.lastBlocks = [];

        // Offscreen canvas for frame capture
        this._offscreen = document.createElement('canvas');
        this._offCtx = this._offscreen.getContext('2d');

        // Overlay animation loop
        this._animFrame = null;
        this._drawOverlay = this._drawOverlay.bind(this);
    }

    // ── Start camera + WebSocket ──────────────────────────────
    async start() {
        try {
            this.stream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } }
            });
            this.video.srcObject = this.stream;
            await this.video.play();
            this._setStatus('🟢 Live', '#16a34a');

            // Open WebSocket
            const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
            this.ws = new WebSocket(`${proto}//${location.host}/ws/camera/`);
            this.ws.binaryType = 'arraybuffer';

            this.ws.onopen = () => {
                // Send initial language settings
                this._sendControl();
                // Start capture loop every 2 s
                this.captureLoop = setInterval(() => this._captureAndSend(), 2000);
            };

            this.ws.onmessage = (ev) => {
                try {
                    const msg = JSON.parse(ev.data);
                    if (msg.type === 'result') {
                        this.lastBlocks = msg.blocks || [];
                        this._logBlocks(msg.blocks);
                    } else if (msg.type === 'error') {
                        console.warn('Camera WS error:', msg.message);
                    }
                } catch (e) { console.error(e); }
            };

            this.ws.onerror = () => this._setStatus('⚠ WS error', '#dc2626');
            this.ws.onclose = () => this._setStatus('🔴 Disconnected', '#9ca3af');

            // Start overlay draw loop
            this._animFrame = requestAnimationFrame(this._drawOverlay);

            // Re-send language when selector changes
            this.langSelect.addEventListener('change', () => this._sendControl());

        } catch (err) {
            console.error('Camera error:', err);
            this._setStatus('❌ Camera denied', '#dc2626');
            alert('Camera access was denied. Please allow camera access in your browser settings.');
        }
    }

    // ── Stop everything ───────────────────────────────────────
    stop() {
        clearInterval(this.captureLoop);
        if (this._animFrame) cancelAnimationFrame(this._animFrame);
        if (this.ws) { this.ws.close(); this.ws = null; }
        if (this.stream) { this.stream.getTracks().forEach(t => t.stop()); this.stream = null; }
        this.video.srcObject = null;
        this.lastBlocks = [];
        if (this.ctx) {
            this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        }
        this._setStatus('Camera off', '#6b7280');
    }

    // ── Capture a frame and send as JPEG binary ───────────────
    _captureAndSend() {
        if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
        if (!this.video.videoWidth) return;

        this._offscreen.width = this.video.videoWidth;
        this._offscreen.height = this.video.videoHeight;
        this._offCtx.drawImage(this.video, 0, 0);

        this._offscreen.toBlob((blob) => {
            if (!blob) return;
            blob.arrayBuffer().then(buf => {
                if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                    this.ws.send(buf);
                }
            });
        }, 'image/jpeg', 0.75);
    }

    // ── Send language control message ─────────────────────────
    _sendControl() {
        if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
        this.ws.send(JSON.stringify({
            target_lang: this.langSelect ? this.langSelect.value : 'en',
            source_lang: 'auto',
        }));
    }

    // ── Draw overlay on animation frame ──────────────────────
    _drawOverlay() {
        if (!this.ctx || !this.canvas || !this.video.videoWidth) {
            this._animFrame = requestAnimationFrame(this._drawOverlay);
            return;
        }

        // Keep canvas size in sync with the video element's rendered size
        const rect = this.video.getBoundingClientRect();
        if (this.canvas.width !== rect.width || this.canvas.height !== rect.height) {
            this.canvas.width = rect.width;
            this.canvas.height = rect.height;
        }

        // Scale factor: video native → displayed
        const scaleX = rect.width / (this.video.videoWidth || 1);
        const scaleY = rect.height / (this.video.videoHeight || 1);

        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);

        for (const block of this.lastBlocks) {
            const x = block.x * scaleX;
            const y = block.y * scaleY;
            const w = block.w * scaleX;
            const h = block.h * scaleY;

            // Semi-transparent background box
            this.ctx.fillStyle = 'rgba(30, 30, 60, 0.72)';
            this.ctx.beginPath();
            this.ctx.roundRect(x, y, w, h, 4);
            this.ctx.fill();

            // Translated text
            const fontSize = Math.max(12, Math.min(h * 0.75, 22));
            this.ctx.font = `600 ${fontSize}px Inter, system-ui, sans-serif`;
            this.ctx.fillStyle = '#ffffff';
            this.ctx.textBaseline = 'middle';

            // Clip text to box width
            let text = block.translated;
            while (this.ctx.measureText(text).width > w - 6 && text.length > 1) {
                text = text.slice(0, -1);
            }
            if (text !== block.translated) text += '…';

            this.ctx.fillText(text, x + 4, y + h / 2);
        }

        this._animFrame = requestAnimationFrame(this._drawOverlay);
    }

    // ── Append to the log panel ───────────────────────────────
    _logBlocks(blocks) {
        if (!this.log || !blocks || !blocks.length) return;
        // Remove placeholder
        const placeholder = this.log.querySelector('p');
        if (placeholder) placeholder.remove();

        const entry = document.createElement('div');
        entry.style.cssText = 'border-bottom:1px solid #f3f4f6;padding:6px 0;';
        const time = new Date().toLocaleTimeString();
        entry.innerHTML = blocks.map(b =>
            `<div style="margin-bottom:3px;">
                <span style="color:#9ca3af;font-size:0.75rem;">${time}</span>
                <span style="color:#ef4444;"> ${this._esc(b.original)}</span>
                <span style="color:#374151;"> → </span>
                <span style="color:#2563eb;font-weight:600;">${this._esc(b.translated)}</span>
             </div>`
        ).join('');
        this.log.prepend(entry);                     // newest on top

        // Keep at most 50 entries
        while (this.log.children.length > 50) this.log.lastChild.remove();
    }

    _setStatus(text, color) {
        if (this.statusBadge) {
            this.statusBadge.textContent = text;
            this.statusBadge.style.background = color || 'rgba(0,0,0,.55)';
        }
    }

    _esc(str) {
        return String(str)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.cameraTranslator = new CameraTranslator();
});
