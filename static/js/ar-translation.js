class ARTranslator {
    constructor() {
        this.video = document.getElementById('arVideo');
        this.canvas = document.getElementById('arCanvas');
        this.ctx = this.canvas.getContext('2d');
        this.startBtn = document.getElementById('startAR');
        this.stopBtn = document.getElementById('stopAR');
        this.targetLang = document.getElementById('arTargetLanguage');
        this.statusDot = document.getElementById('arStatusDot');
        this.statusText = document.getElementById('arStatusText');

        // Depth Controls
        this.depthIntensity = document.getElementById('depthIntensity');
        this.enableOcclusion = document.getElementById('enableOcclusion');
        this.spatialScaling = document.getElementById('spatialScaling');
        this.magicLens = document.getElementById('magicLens');
        this.spatial3DMode = document.getElementById('spatial3DMode');
        this.interactionMode = document.getElementById('interactionMode');

        this.isStreaming = false;
        this.processingFrame = false;
        this.lastResults = [];
        this.segmentationMask = null;

        this.renderer3D = new AR3DRenderer('threeJsContainer');
        this.initDepthModel();
        this.bindEvents();

        // 🧤 Handle Spatial Toss Feedback
        window.addEventListener('ar-toss-save', (e) => {
            this.showTossNotification(e.detail.text);
        });
    }

    showTossNotification(text) {
        // Simple visual toast for "saving" the text
        const toast = document.createElement('div');
        toast.style.cssText = `
            position: fixed; bottom: 20px; right: 20px;
            background: #f9d423; color: black; padding: 12px 20px;
            border-radius: 10px; font-weight: bold; box-shadow: 0 5px 15px rgba(0,0,0,0.3);
            z-index: 10000; animation: fadeIn 0.3s ease-out;
        `;
        toast.innerHTML = `🧤 Saved to Clipboard: "${text}"`;
        document.body.appendChild(toast);
        setTimeout(() => toast.remove(), 3000);
    }

    initDepthModel() {
        this.selfieSegmentation = new SelfieSegmentation({
            locateFile: (file) => {
                return `https://cdn.jsdelivr.net/npm/@mediapipe/selfie_segmentation/${file}`;
            }
        });

        this.selfieSegmentation.setOptions({
            modelSelection: 1, // 0 for general, 1 for landscape (better for depth)
        });

        this.selfieSegmentation.onResults((results) => {
            this.segmentationMask = results.segmentationMask;
        });
    }

    bindEvents() {
        this.startBtn.addEventListener('click', () => this.startAR());
        this.stopBtn.addEventListener('click', () => this.stopAR());
    }

    async startAR() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: {
                    facingMode: 'environment',
                    width: { ideal: 1280 },
                    height: { ideal: 720 }
                }
            });

            this.video.srcObject = stream;
            this.isStreaming = true;

            this.startBtn.disabled = true;
            this.stopBtn.disabled = false;

            this.statusDot.className = 'status-dot active';
            this.statusText.textContent = 'AR System Active (Depth Sensing On)';

            this.video.onloadedmetadata = () => {
                this.canvas.width = this.video.videoWidth;
                this.canvas.height = this.video.videoHeight;
                this.processLoop();
                this.renderLoop();
            };

        } catch (error) {
            console.error('AR Camera Error:', error);
            alert('Could not access camera. Please check permissions.');
        }
    }

    stopAR() {
        if (this.video.srcObject) {
            this.video.srcObject.getTracks().forEach(track => track.stop());
        }
        this.isStreaming = false;
        this.startBtn.disabled = false;
        this.stopBtn.disabled = true;
        this.statusDot.className = 'status-dot';
        this.statusText.textContent = 'AR System Stopped';

        this.lastResults = [];
        this.segmentationMask = null;
        this.renderer3D.clear();
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    }

    async processLoop() {
        if (!this.isStreaming) return;

        // Run Segmentation for Depth/Occlusion
        await this.selfieSegmentation.send({ image: this.video });

        // 🟢 Unified Spatial Tracking (Face + Hands)
        if (this.spatial3DMode && this.spatial3DMode.checked) {
            await this.renderer3D.updateSpatialTracking(this.video);
        }

        // Run OCR Translation
        if (!this.processingFrame) {
            this.captureAndTranslate();
        }

        // Run segmentation as fast as possible for smooth occlusion, 
        // OCR remains throttled
        setTimeout(() => this.processLoop(), 30);
    }

    async captureAndTranslate() {
        this.processingFrame = true;

        try {
            const offscreen = document.createElement('canvas');
            offscreen.width = this.video.videoWidth;
            offscreen.height = this.video.videoHeight;
            const oCtx = offscreen.getContext('2d');
            oCtx.drawImage(this.video, 0, 0);

            const base64Image = offscreen.toDataURL('image/jpeg', 0.8);

            const response = await fetch('/api/ar-translate/', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    image: base64Image,
                    target_language: this.targetLang.value,
                    source_language: 'auto'
                })
            });

            const data = await response.json();
            if (data.status === 'success') {
                this.lastResults = data.results;
            }
        } catch (error) {
            console.error('AR Processing Error:', error);
        } finally {
            // Wait 1s before next OCR to save battery/server
            setTimeout(() => { this.processingFrame = false; }, 1000);
        }
    }

    renderLoop() {
        if (!this.isStreaming) return;

        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);

        // 💎 3D Spatial Mode
        if (this.spatial3DMode && this.spatial3DMode.checked) {
            this.renderer3D.updateHolograms(this.lastResults);
            requestAnimationFrame(() => this.renderLoop());
            return;
        } else {
            this.renderer3D.clear();
        }

        this.lastResults.forEach(res => {
            const { bbox, translated_text, bg_color, text_color } = res;

            // 1. Calculate Spatial Scaling (far items are smaller)
            let scaleFactor = 1.0;
            if (this.spatialScaling.checked) {
                // Assuming standard sign size, smaller bboxes are further away
                // Reference height: 50px at 2 meters
                const referenceHeight = 60;
                scaleFactor = Math.min(1.5, Math.max(0.6, bbox.h / referenceHeight));
            }

            // 2. Depth/Occlusion Check
            let isOccluded = false;
            if (this.enableOcclusion.checked && this.segmentationMask) {
                // Check if the center of the bbox is in the foreground (person/hand)
                // We sample the mask at the center of the bounding box
                const tempCanvas = document.createElement('canvas');
                tempCanvas.width = 1;
                tempCanvas.height = 1;
                const tCtx = tempCanvas.getContext('2d');

                // Draw a 1x1 pixel from the mask at the bbox center
                tCtx.drawImage(this.segmentationMask, bbox.x + (bbox.w / 2), bbox.y + (bbox.h / 2), 1, 1, 0, 0, 1, 1);
                const maskPixel = tCtx.getImageData(0, 0, 1, 1).data;

                // If mask pixel is "bright", it means foreground (person)
                const threshold = (100 - this.depthIntensity.value) * 2.55;
                if (maskPixel[0] > threshold) {
                    isOccluded = true;
                }
            }

            if (!isOccluded) {
                this.ctx.save();

                // Apply spatial scale and depth-based opacity
                this.ctx.globalAlpha = Math.min(1.0, 0.4 + (scaleFactor * 0.6));

                if (this.magicLens.checked && bg_color && text_color) {
                    // ✨ MAGIC LENS RENDERING (In-situ replacement)
                    // 1. Draw "Inpaint" Background (wipes original text)
                    this.ctx.fillStyle = bg_color;
                    this.ctx.fillRect(bbox.x - 2, bbox.y - 2, bbox.w + 4, bbox.h + 4);

                    // 2. Draw Translated Text in original color
                    this.ctx.fillStyle = text_color;
                    const baseFontSize = Math.max(12, bbox.h * 0.85);
                    const finalFontSize = baseFontSize * scaleFactor;

                    this.ctx.font = `bold ${finalFontSize}px Poppins, sans-serif`;
                    this.ctx.textBaseline = 'middle';
                    this.ctx.textAlign = 'center';
                    this.ctx.fillText(translated_text, bbox.x + (bbox.w / 2), bbox.y + (bbox.h / 2));
                } else {
                    // 🟦 CLASSIC AR OVERLAY
                    const radius = 8;
                    this.ctx.fillStyle = 'rgba(102, 126, 234, 0.85)';
                    this.ctx.beginPath();
                    this.ctx.roundRect(bbox.x, bbox.y, bbox.w, bbox.h, radius);
                    this.ctx.fill();

                    // Draw Text
                    this.ctx.fillStyle = 'white';
                    const baseFontSize = Math.max(12, bbox.h * 0.7);
                    const finalFontSize = baseFontSize * scaleFactor;

                    this.ctx.font = `bold ${finalFontSize}px Poppins, sans-serif`;
                    this.ctx.textBaseline = 'middle';
                    this.ctx.textAlign = 'center';
                    this.ctx.fillText(translated_text, bbox.x + (bbox.w / 2), bbox.y + (bbox.h / 2));
                }

                this.ctx.restore();
            }
        });

        requestAnimationFrame(() => this.renderLoop());
    }
}

document.addEventListener('DOMContentLoaded', () => {
    new ARTranslator();
});
