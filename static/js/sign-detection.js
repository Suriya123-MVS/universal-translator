// Sign Language Detection JavaScript

class SignDetector {
    constructor() {
        this.video = null;
        this.canvas = null;
        this.ctx = null;
        this.isDetecting = false;
        this.detectedSigns = [];
        this.prevFrame = null;
        this.centroidHistory = [];
        this.lastDetectTs = 0;
        this.cooldownMs = 1200;
        this.hands = null;
        this.useHands = false;
        this.wristHistory = [];
        this.fingerspellingText = '';
        this.lastLetter = null;
        this.letterStableCount = 0;
        this.lastLetterTs = 0;
        this.initializeElements();
        this.bindEvents();
    }

    initializeElements() {
        this.video = document.getElementById('videoFeed');
        this.canvas = document.getElementById('detectionCanvas');
        this.ctx = this.canvas.getContext('2d');
        this.startBtn = document.getElementById('startCamera');
        this.stopBtn = document.getElementById('stopCamera');
        this.statusIndicator = document.getElementById('statusIndicator');
        this.statusText = document.querySelector('.status-text');
        this.signsList = document.getElementById('signsList');
        this.outputText = document.getElementById('outputText');
        this.signTargetLang = document.getElementById('signTargetLanguage');
    }

    bindEvents() {
        this.startBtn.addEventListener('click', () => this.startCamera());
        this.stopBtn.addEventListener('click', () => this.stopCamera());
    }

    async startCamera() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: {
                    width: 640,
                    height: 480,
                    facingMode: 'user'
                }
            });

            this.video.srcObject = stream;
            this.video.play();

            this.startBtn.disabled = true;
            this.stopBtn.disabled = false;

            this.updateStatus('active', 'Camera started - Make sign language gestures');
            await this.initHands();
            this.startDetection();

        } catch (error) {
            console.error('Error accessing camera:', error);
            this.showError('Camera access denied. Please allow camera access and try again.');
        }
    }

    stopCamera() {
        if (this.video.srcObject) {
            const tracks = this.video.srcObject.getTracks();
            tracks.forEach(track => track.stop());
            this.video.srcObject = null;
        }

        this.startBtn.disabled = false;
        this.stopBtn.disabled = true;
        this.isDetecting = false;

        this.updateStatus('inactive', 'Camera stopped');
        this.clearResults();
    }

    startDetection() {
        this.isDetecting = true;
        this.detectSigns();
    }

    async detectSigns() {
        if (!this.isDetecting) return;

        if (this.video.readyState >= 2) {
            if (this.useHands && this.hands) {
                await this.hands.send({ image: this.video });
            } else {
            if (this.canvas.width !== this.video.videoWidth || this.canvas.height !== this.video.videoHeight) {
                this.canvas.width = this.video.videoWidth;
                this.canvas.height = this.video.videoHeight;
            }
            this.ctx.drawImage(this.video, 0, 0, this.canvas.width, this.canvas.height);
            const frame = this.ctx.getImageData(0, 0, this.canvas.width, this.canvas.height);
            const w = frame.width, h = frame.height;
            let changed = 0;
            let sumX = 0;
            let sumY = 0;
            if (this.prevFrame) {
                const a = frame.data;
                const b = this.prevFrame.data;
                for (let i = 0; i < a.length; i += 4) {
                    const dr = Math.abs(a[i] - b[i]);
                    const dg = Math.abs(a[i + 1] - b[i + 1]);
                    const db = Math.abs(a[i + 2] - b[i + 2]);
                    const diff = dr + dg + db;
                    if (diff > 40) {
                        changed++;
                        const idx = i / 4;
                        const x = idx % w;
                        const y = Math.floor(idx / w);
                        sumX += x;
                        sumY += y;
                    }
                }
                const motionFrac = changed / (w * h);
                if (changed > 0) {
                    const cx = sumX / changed;
                    const cy = sumY / changed;
                    this.centroidHistory.push({ x: cx, y: cy, t: Date.now() });
                    if (this.centroidHistory.length > 20) this.centroidHistory.shift();
                }
                const now = Date.now();
                const canDetect = now - this.lastDetectTs > this.cooldownMs;
                if (motionFrac > 0.02 && canDetect) {
                    const xs = this.centroidHistory.map(p => p.x);
                    if (xs.length >= 8) {
                        let signChanges = 0;
                        let amp = 0;
                        for (let i = 1; i < xs.length; i++) {
                            const dx = xs[i] - xs[i - 1];
                            const prevDx = i > 1 ? xs[i - 1] - xs[i - 2] : dx;
                            if ((dx > 0 && prevDx < 0) || (dx < 0 && prevDx > 0)) signChanges++;
                        }
                        const minX = Math.min(...xs);
                        const maxX = Math.max(...xs);
                        amp = (maxX - minX) / w;
                        if (signChanges >= 2 && amp > 0.15) {
                            this.lastDetectTs = now;
                            const conf = Math.min(1, 0.6 + amp);
                            this.addDetectedSign({ sign: '👋', text: 'hello', confidence: conf });
                        }
                    }
                }
            }
            this.prevFrame = frame;
            }
        }

        // Continue detection loop
        requestAnimationFrame(() => this.detectSigns());
    }

    addDetectedSign(signData) {
        // Require high confidence for exact match
        if (signData.confidence && signData.confidence < 0.9) return;

        // Avoid rapid duplicates
        const recentSigns = this.detectedSigns.slice(-1);
        const isDuplicate = recentSigns.some(sign =>
            sign.text === signData.text &&
            Date.now() - sign.timestamp < 1500
        );

        if (isDuplicate) return;

        // Keep only the latest gesture for exact output
        signData.timestamp = Date.now();
        this.detectedSigns = [signData];

        this.updateResults();

        // Translate only the latest detected sign text
        const latestText = signData.text;
        if (latestText) {
            this.translateDetectedText(latestText);
        }
    }

    updateResults() {
        // Update signs list — show only the latest detected gesture
        if (this.detectedSigns.length === 0) {
            this.signsList.innerHTML = '<p class="placeholder">No signs detected yet</p>';
        } else {
            const sign = this.detectedSigns[0];
            this.signsList.innerHTML = `
                <div class="detected-sign-item">
                    <div class="sign-gesture">${sign.sign}</div>
                    <div class="sign-text">${sign.text}</div>
                    <div class="sign-confidence">${Math.round(sign.confidence * 100)}%</div>
                </div>
            `;
        }

        // Update text output — exact latest sign text only
        const latestText = this.detectedSigns[0] ? this.detectedSigns[0].text : '';
        if (latestText) {
            this.outputText.innerHTML = `<div class="result-text">${latestText}</div>`;
        } else {
            this.outputText.innerHTML = '<p class="placeholder">Translated text will appear here</p>';
        }
    }

    async translateDetectedText(text) {
        try {
            const target_lang = this.signTargetLang ? this.signTargetLang.value : 'en';
            const response = await fetch('/api/translate-sign-text/', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ detected_text: text, target_lang })
            });

            const result = await response.json();
            if (result.translated_text) {
                this.outputText.innerHTML = `<div class="result-text">${result.translated_text}</div>`;
            }
        } catch (e) {
            console.error('Sign translation error:', e);
        }
    }

    updateStatus(status, message) {
        this.statusIndicator.className = `status-indicator ${status}`;
        this.statusText.textContent = message;
    }

    clearResults() {
        this.detectedSigns = [];
        this.signsList.innerHTML = '<p class="placeholder">No signs detected yet</p>';
        this.outputText.innerHTML = '<p class="placeholder">Translated text will appear here</p>';
    }

    showError(message) {
        this.showNotification(message, 'error');
    }

    showNotification(message, type) {
        // Remove existing notifications
        const existing = document.querySelector('.notification');
        if (existing) {
            existing.remove();
        }

        const notification = document.createElement('div');
        notification.className = `notification notification-${type}`;
        notification.innerHTML = `
            <div class="notification-content">
                <i class="fas fa-${type === 'success' ? 'check-circle' : 'exclamation-circle'}"></i>
                <span>${message}</span>
            </div>
        `;

        // Add notification styles
        notification.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            background: ${type === 'success' ? '#4ecdc4' : '#ff6b6b'};
            color: white;
            padding: 1rem 1.5rem;
            border-radius: 10px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.2);
            z-index: 10000;
            animation: slideIn 0.3s ease;
        `;

        document.body.appendChild(notification);

        // Auto remove after 5 seconds
        setTimeout(() => {
            notification.style.animation = 'slideOut 0.3s ease';
            setTimeout(() => notification.remove(), 300);
        }, 5000);
    }
    async initHands() {
        if (this.hands) { this.useHands = true; return; }
        try {
            const loadScript = (src) => new Promise((resolve, reject) => {
                const s = document.createElement('script');
                s.src = src; s.onload = resolve; s.onerror = reject; document.head.appendChild(s);
            });
            await loadScript('https://cdn.jsdelivr.net/npm/@mediapipe/hands/hands.js');
            this.hands = new Hands({ locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}` });
            this.hands.setOptions({ maxNumHands: 2, modelComplexity: 1, minDetectionConfidence: 0.7, minTrackingConfidence: 0.6 });
            this.hands.onResults((res) => this.handleHandsResults(res));
            this.useHands = true;
        } catch (e) {
            this.useHands = false;
        }
    }
    handleHandsResults(results) {
        const now = Date.now();
        const canDetect = now - this.lastDetectTs > this.cooldownMs;
        if (!results || !results.multiHandLandmarks || results.multiHandLandmarks.length === 0) return;
        const ls = results.multiHandLandmarks;

        // Fingerspelling: classify letters from first hand landmarks
        const letterRes = this.classifyLetter(ls[0]);
        if (letterRes && letterRes.confidence >= 0.9) {
            if (this.lastLetter === letterRes.letter) {
                this.letterStableCount++;
            } else {
                this.lastLetter = letterRes.letter;
                this.letterStableCount = 1;
            }

            if (this.letterStableCount >= 6) {
                if (this.fingerspellingText.length === 0 || this.fingerspellingText.slice(-1) !== letterRes.letter) {
                    this.fingerspellingText += letterRes.letter;
                    this.outputText.innerHTML = `<div class="result-text">${this.fingerspellingText}</div>`;
                    this.lastLetterTs = now;
                }
            }

            // Translate after a pause in letters
            if (this.fingerspellingText && now - this.lastLetterTs > 1500) {
                this.translateDetectedText(this.fingerspellingText);
            }
            return;
        }

        if (ls.length >= 1) {
            const l0 = ls[0];
            const wrist = l0[0];
            const thumbTip = l0[4];
            const indexTip = l0[8];
            this.wristHistory.push({ x: wrist.x, t: now });
            if (this.wristHistory.length > 25) this.wristHistory.shift();
            if (canDetect) {
                const xs = this.wristHistory.map(p => p.x);
                if (xs.length >= 12) {
                    let signChanges = 0;
                    for (let i = 2; i < xs.length; i++) {
                        const dx = xs[i] - xs[i - 1];
                        const pdx = xs[i - 1] - xs[i - 2];
                        if ((dx > 0 && pdx < 0) || (dx < 0 && pdx > 0)) signChanges++;
                    }
                    const minX = Math.min(...xs);
                    const maxX = Math.max(...xs);
                    const amp = maxX - minX;
                    if (signChanges >= 3 && amp > 0.12) {
                        this.lastDetectTs = now;
                        this.addDetectedSign({ sign: '👋', text: 'hello', confidence: Math.min(1, 0.7 + amp) });
                        return;
                    }
                }
            }
            if (canDetect) {
                const up = thumbTip.y < wrist.y - 0.1 && indexTip.y < wrist.y - 0.05;
                const down = thumbTip.y > wrist.y + 0.12;
                if (up) {
                    this.lastDetectTs = now;
                    this.addDetectedSign({ sign: '👍', text: 'yes', confidence: 0.92 });
                    return;
                }
                if (down) {
                    this.lastDetectTs = now;
                    this.addDetectedSign({ sign: '👎', text: 'no', confidence: 0.93 });
                    return;
                }
            }
        }
        if (ls.length >= 2 && canDetect) {
            const a = ls[0][5];
            const b = ls[1][5];
            const dx = Math.abs(a.x - b.x);
            const dy = Math.abs(a.y - b.y);
            if (dx < 0.08 && dy < 0.08) {
                this.lastDetectTs = now;
                this.addDetectedSign({ sign: '🙏', text: 'thank you', confidence: 0.9 });
            }
        }
    }

    // Helper: classify simple ASL-like letters using landmark heuristics
    classifyLetter(lm) {
        if (!lm || lm.length < 21) return null;
        const wrist = lm[0];
        const thumbTip = lm[4];
        const indexTip = lm[8];
        const middleTip = lm[12];
        const ringTip = lm[16];
        const pinkyTip = lm[20];
        const indexMCP = lm[5];
        const middleMCP = lm[9];
        const ringMCP = lm[13];
        const pinkyMCP = lm[17];
        const thumbMCP = lm[2];

        const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
        const base = dist(wrist, indexMCP) + 1e-6;

        const isExtended = (tip, mcp) => {
            const d = dist(tip, mcp) / base;
            return d > 0.28 && tip.y < mcp.y - 0.02;
        };
        const isCurled = (tip, mcp) => {
            const d = dist(tip, mcp) / base;
            return d < 0.2 || tip.y > mcp.y + 0.02;
        };

        const idxExt = isExtended(indexTip, indexMCP);
        const midExt = isExtended(middleTip, middleMCP);
        const ringExt = isExtended(ringTip, ringMCP);
        const pinkExt = isExtended(pinkyTip, pinkyMCP);
        const thumbExt = isExtended(thumbTip, thumbMCP);

        const idxCur = isCurled(indexTip, indexMCP);
        const midCur = isCurled(middleTip, middleMCP);
        const ringCur = isCurled(ringTip, ringMCP);
        const pinkCur = isCurled(pinkyTip, pinkyMCP);
        const thumbCur = isCurled(thumbTip, thumbMCP);

        // L: index and thumb extended, others curled
        if (idxExt && thumbExt && midCur && ringCur && pinkCur) {
            return { letter: 'L', confidence: 0.95 };
        }
        // V: index + middle extended, ring + pinky curled
        if (idxExt && midExt && ringCur && pinkCur) {
            return { letter: 'V', confidence: 0.93 };
        }
        // Y: thumb + pinky extended, index/middle/ring curled
        if (thumbExt && pinkExt && idxCur && midCur && ringCur) {
            return { letter: 'Y', confidence: 0.92 };
        }
        // O: thumb and index tips close together
        const thumbIndexDist = dist(thumbTip, indexTip) / base;
        if (thumbIndexDist < 0.12 && midCur && ringCur && pinkCur) {
            return { letter: 'O', confidence: 0.9 };
        }
        // A: all fingers curled, thumb near index
        if (idxCur && midCur && ringCur && pinkCur && thumbIndexDist < 0.18) {
            return { letter: 'A', confidence: 0.9 };
        }
        // B: index/middle/ring/pinky extended, thumb curled across palm
        const thumbAcrossPalm = thumbCur && thumbTip.x > wrist.x - 0.05 && thumbTip.x < wrist.x + 0.15;
        if (idxExt && midExt && ringExt && pinkExt && thumbAcrossPalm) {
            return { letter: 'B', confidence: 0.9 };
        }
        return null;
    }
}

// Initialize when DOM is loaded
document.addEventListener('DOMContentLoaded', function () {
    new SignDetector();

    // Add detection styles
    const style = document.createElement('style');
    style.textContent = `
        .camera-container {
            position: relative;
            max-width: 640px;
            margin: 0 auto;
        }
        
        #videoFeed {
            width: 100%;
            height: auto;
            border-radius: 15px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
        }
        
        .camera-overlay {
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            pointer-events: none;
        }
        
        .detection-box {
            position: absolute;
            top: 50%;
            left: 50%;
            width: 200px;
            height: 200px;
            border: 3px solid #667eea;
            border-radius: 15px;
            transform: translate(-50%, -50%);
            animation: detectionPulse 2s infinite;
        }
        
        @keyframes detectionPulse {
            0%, 100% { opacity: 0.5; transform: translate(-50%, -50%) scale(1); }
            50% { opacity: 1; transform: translate(-50%, -50%) scale(1.05); }
        }
        
        .camera-controls {
            display: flex;
            gap: 1rem;
            justify-content: center;
            margin-top: 1rem;
        }
        
        .detection-status {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            margin-bottom: 1.5rem;
            padding: 1rem;
            background: #f8f9fa;
            border-radius: 10px;
        }
        
        .status-indicator {
            width: 12px;
            height: 12px;
            border-radius: 50%;
            background: #ccc;
        }
        
        .status-indicator.active {
            background: #4ecdc4;
            animation: statusPulse 1s infinite;
        }
        
        .status-indicator.inactive {
            background: #ff6b6b;
        }
        
        @keyframes statusPulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        
        .detected-signs, .text-output {
            margin-bottom: 2rem;
        }
        
        .detected-signs h3, .text-output h3 {
            font-size: 1.1rem;
            font-weight: 600;
            margin-bottom: 1rem;
            color: #333;
        }
        
        .signs-list {
            max-height: 200px;
            overflow-y: auto;
        }
        
        .detected-sign-item {
            display: flex;
            align-items: center;
            gap: 1rem;
            padding: 0.75rem;
            background: white;
            border-radius: 10px;
            margin-bottom: 0.5rem;
            box-shadow: 0 2px 5px rgba(0, 0, 0, 0.1);
        }
        
        .sign-gesture {
            font-size: 1.5rem;
            min-width: 30px;
            text-align: center;
        }
        
        .sign-text {
            flex: 1;
            font-weight: 500;
            color: #333;
        }
        
        .sign-confidence {
            font-size: 0.8rem;
            color: #666;
            background: #f0f0f0;
            padding: 0.25rem 0.5rem;
            border-radius: 10px;
        }
        
        .output-text {
            background: white;
            padding: 1rem;
            border-radius: 10px;
            border: 1px solid #e1e5e9;
            min-height: 60px;
        }
        
        .result-text {
            color: #333;
            font-weight: 500;
            line-height: 1.6;
        }
        
        .placeholder {
            color: #666;
            font-style: italic;
            margin: 0;
        }
        
        .supported-signs {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 1rem;
        }
        
        .sign-item {
            display: flex;
            align-items: center;
            gap: 1rem;
            padding: 1rem;
            background: #f8f9fa;
            border-radius: 10px;
            border-left: 4px solid #667eea;
        }
        
        .sign-icon {
            font-size: 2rem;
            min-width: 40px;
            text-align: center;
        }
        
        .sign-info h4 {
            margin: 0 0 0.25rem 0;
            color: #333;
            font-weight: 600;
        }
        
        .sign-info p {
            margin: 0;
            color: #666;
            font-size: 0.9rem;
        }
    `;
    document.head.appendChild(style);
});
