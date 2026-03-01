// Video Dubbing JavaScript

class VideoDubber {
    constructor() {
        this.uploadedVideo = null;
        this.isProcessing = false;
        this.initializeElements();
        this.bindEvents();
    }

    initializeElements() {
        this.videoUploadArea = document.getElementById('videoUploadArea');
        this.videoInput = document.getElementById('videoInput');
        this.videoPreview = document.getElementById('videoPreview');
        this.previewVideo = document.getElementById('previewVideo');
        this.videoInfo = document.getElementById('videoInfo');
        this.sourceLanguage = document.getElementById('sourceLanguage');
        this.targetLanguage = document.getElementById('targetLanguage');
        this.preserveOriginal = document.getElementById('preserveOriginal');
        this.syncLipMovement = document.getElementById('syncLipMovement');
        this.processBtn = document.getElementById('processVideo');
        this.processingPanel = document.getElementById('processingPanel');
        this.resultsPanel = document.getElementById('resultsPanel');
        this.originalText = document.getElementById('originalText');
        this.translatedText = document.getElementById('translatedText');
        this.videoResult = document.getElementById('videoResult');
        this.dubbedVideo = document.getElementById('dubbedVideo');
        this.downloadBtn = document.getElementById('downloadVideo');
        this.liveDubbingToggle = document.getElementById('liveDubbingMode');
    }

    bindEvents() {
        // Video upload events
        this.videoUploadArea.addEventListener('click', () => this.videoInput.click());
        this.videoInput.addEventListener('change', (e) => this.handleVideoSelect(e));
        
        // Drag and drop events
        this.videoUploadArea.addEventListener('dragover', (e) => this.handleDragOver(e));
        this.videoUploadArea.addEventListener('dragleave', (e) => this.handleDragLeave(e));
        this.videoUploadArea.addEventListener('drop', (e) => this.handleDrop(e));
        
        // Process video
        this.processBtn.addEventListener('click', () => this.processVideo());
        
        // Download video
        this.downloadBtn.addEventListener('click', () => this.downloadVideo());

        // Live Dubbing Initialization
        this.liveDubbingToggle.addEventListener('change', () => {
            if (this.liveDubbingToggle.checked) {
                this.initLiveDubbing();
            } else {
                this.stopLiveDubbing();
            }
        });
    }

    initLiveDubbing() {
        if (!this.uploadedVideo) {
            this.showError('Upload a video first to enable live dubbing.');
            this.liveDubbingToggle.checked = false;
            return;
        }
        this.liveEngine = new LiveDubEngine(this.previewVideo, this.targetLanguage.value);
        this.showSuccess('Real-Time Streaming Dubbing Active.');
    }

    stopLiveDubbing() {
        if (this.liveEngine) {
            this.liveEngine.stop();
            this.liveEngine = null;
        }
    }

    handleDragOver(e) {
        e.preventDefault();
        this.videoUploadArea.classList.add('drag-over');
    }

    handleDragLeave(e) {
        e.preventDefault();
        this.videoUploadArea.classList.remove('drag-over');
    }

    handleDrop(e) {
        e.preventDefault();
        this.videoUploadArea.classList.remove('drag-over');
        const files = Array.from(e.dataTransfer.files);
        const videoFile = files.find(file => file.type.startsWith('video/'));
        if (videoFile) {
            this.handleVideoFile(videoFile);
        }
    }

    handleVideoSelect(e) {
        const file = e.target.files[0];
        if (file) {
            this.handleVideoFile(file);
        }
    }

    handleVideoFile(file) {
        if (!file.type.startsWith('video/')) {
            this.showError('Please select a valid video file');
            return;
        }

        this.uploadedVideo = file;
        this.displayVideoPreview(file);
        this.showSuccess('Video uploaded successfully!');
    }

    displayVideoPreview(file) {
        const url = URL.createObjectURL(file);
        this.previewVideo.src = url;
        this.videoPreview.style.display = 'block';
        
        this.videoInfo.innerHTML = `
            <div class="video-details">
                <h4>${file.name}</h4>
                <p>Size: ${this.formatFileSize(file.size)}</p>
                <p>Type: ${file.type}</p>
            </div>
        `;
    }

    formatFileSize(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }

    async processVideo() {
        if (!this.uploadedVideo) {
            this.showError('Please upload a video first');
            return;
        }

        this.isProcessing = true;
        this.processBtn.disabled = true;
        this.processBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Processing...';
        
        this.processingPanel.style.display = 'block';
        this.resultsPanel.style.display = 'none';

        try {
            // Simulate processing steps
            await this.simulateProcessingSteps();
            
            // Process video with API
            const result = await this.uploadVideoToAPI();
            this.displayResults(result);
            
        } catch (error) {
            console.error('Video processing error:', error);
            this.showError('Failed to process video. Please try again.');
        } finally {
            this.isProcessing = false;
            this.processBtn.disabled = false;
            this.processBtn.innerHTML = '<i class="fas fa-cogs"></i> Start Dubbing Process';
        }
    }

    async simulateProcessingSteps() {
        const steps = [
            { id: 'extractAudio', duration: 2000 },
            { id: 'transcribeAudio', duration: 3000 },
            { id: 'translateText', duration: 2000 },
            { id: 'generateAudio', duration: 4000 },
            { id: 'mergeVideo', duration: 3000 }
        ];

        for (const step of steps) {
            await this.updateProcessingStep(step.id, 'processing');
            await this.delay(step.duration);
            await this.updateProcessingStep(step.id, 'completed');
        }
    }

    updateProcessingStep(stepId, status) {
        const stepElement = document.getElementById(stepId);
        const statusIcon = stepElement.querySelector('.step-status i');
        
        switch (status) {
            case 'processing':
                statusIcon.className = 'fas fa-spinner fa-spin';
                statusIcon.style.color = '#667eea';
                break;
            case 'completed':
                statusIcon.className = 'fas fa-check';
                statusIcon.style.color = '#4ecdc4';
                break;
            case 'error':
                statusIcon.className = 'fas fa-times';
                statusIcon.style.color = '#ff6b6b';
                break;
        }
    }

    async uploadVideoToAPI() {
        const formData = new FormData();
        formData.append('file', this.uploadedVideo);
        formData.append('target_language', this.targetLanguage.value);
        formData.append('source_language', this.sourceLanguage.value);

        const response = await fetch('/api/upload-video/', {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const result = await response.json();
        
        if (result.status === 'error') {
            throw new Error(result.error || 'Unknown error occurred');
        }

        return result;
    }

    displayResults(result) {
        this.originalText.innerHTML = `
            <div class="result-text">${result.original_text || 'No text extracted'}</div>
        `;

        this.translatedText.innerHTML = `
            <div class="result-text">${result.translated_text || 'No translation available'}</div>
        `;

        if (result.dubbed_video_url) {
            this.dubbedVideo.src = result.dubbed_video_url;
            this.downloadBtn.onclick = () => this.downloadVideo(result.dubbed_video_url);
        }

        this.resultsPanel.style.display = 'block';
        this.showSuccess('Video dubbing completed successfully!');
    }

    downloadVideo(videoUrl = null) {
        if (videoUrl) {
            const a = document.createElement('a');
            a.href = videoUrl;
            a.download = 'dubbed_video.mp4';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            this.showSuccess('Video download started!');
        } else {
            this.showError('No dubbed video available for download');
        }
    }

    delay(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }

    showSuccess(message) {
        this.showNotification(message, 'success');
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
}

/**
 * Real-Time Streaming Neural Dubbing Engine
 * Intercepts video audio and plays back translated stream
 */
class LiveDubEngine {
    constructor(videoElement, targetLang) {
        this.video = videoElement;
        this.targetLang = targetLang;
        this.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        this.socket = null;
        this.mediaRecorder = null;
        this.processor = null;
        this.setupAudioInterception();
        this.connectWS();
    }

    async setupAudioInterception() {
        // 1. Mute the original video audio using AudioContext
        const source = this.audioCtx.createMediaElementSource(this.video);
        const gainNode = this.audioCtx.createGain();
        gainNode.gain.value = 0; // Complete mute
        source.connect(gainNode);
        gainNode.connect(this.audioCtx.destination);

        // 2. Capture audio stream from the video
        const stream = this.video.captureStream() || this.video.mozCaptureStream();
        const audioStream = new MediaStream(stream.getAudioTracks());
        
        // 3. Record audio chunks
        this.mediaRecorder = new MediaRecorder(audioStream, { mimeType: 'audio/webm;codecs=opus' });
        this.mediaRecorder.ondataavailable = (e) => {
            if (e.data.size > 0 && this.socket && this.socket.readyState === WebSocket.OPEN) {
                this.socket.send(e.data);
            }
        };
        this.mediaRecorder.start(1000); // 1-second chunks
    }

    connectWS() {
        const videoId = Math.random().toString(36).substring(7);
        const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
        this.socket = new WebSocket(`${protocol}://${window.location.host}/ws/dubbing/${videoId}/`);
        
        this.socket.onopen = () => {
            this.socket.send(JSON.stringify({ command: 'set_language', language: this.targetLang }));
        };

        this.socket.onmessage = (e) => {
            const data = JSON.parse(e.data);
            if (data.type === 'dub_chunk') {
                this.playDubbedChunk(data.audio);
            }
        };
    }

    async playDubbedChunk(base64Audio) {
        const binaryString = window.atob(base64Audio);
        const len = binaryString.length;
        const bytes = new Uint8Array(len);
        for (let i = 0; i < len; i++) {
            bytes[i] = binaryString.charCodeAt(i);
        }
        
        const audioBuffer = await this.audioCtx.decodeAudioData(bytes.buffer);
        const source = this.audioCtx.createBufferSource();
        source.buffer = audioBuffer;
        source.connect(this.audioCtx.destination);
        source.start(0);
    }

    stop() {
        if (this.mediaRecorder) this.mediaRecorder.stop();
        if (this.socket) this.socket.close();
        if (this.audioCtx) this.audioCtx.close();
    }
}

// Initialize when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    new VideoDubber();
    
    // Add video dubbing styles
    const style = document.createElement('style');
    style.textContent = `
        .video-upload-container {
            position: relative;
        }
        
        .video-preview {
            margin-top: 2rem;
            text-align: center;
        }
        
        .video-preview video {
            max-width: 100%;
            height: auto;
            border-radius: 15px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
        }
        
        .video-info {
            margin-top: 1rem;
            padding: 1rem;
            background: #f8f9fa;
            border-radius: 10px;
        }
        
        .video-details h4 {
            margin: 0 0 0.5rem 0;
            color: #333;
            font-weight: 600;
        }
        
        .video-details p {
            margin: 0.25rem 0;
            color: #666;
            font-size: 0.9rem;
        }
        
        .dubbing-settings {
            display: flex;
            flex-direction: column;
            gap: 1.5rem;
        }
        
        .processing-options {
            background: #f8f9fa;
            padding: 1.5rem;
            border-radius: 10px;
        }
        
        .processing-options h3 {
            margin: 0 0 1rem 0;
            color: #333;
            font-size: 1.1rem;
        }
        
        .option-group {
            margin-bottom: 1rem;
        }
        
        .checkbox-label {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            cursor: pointer;
            font-weight: 500;
        }
        
        .checkbox-label input[type="checkbox"] {
            display: none;
        }
        
        .checkmark {
            width: 20px;
            height: 20px;
            border: 2px solid #667eea;
            border-radius: 4px;
            position: relative;
            transition: all 0.3s ease;
        }
        
        .checkbox-label input[type="checkbox"]:checked + .checkmark {
            background: #667eea;
        }
        
        .checkbox-label input[type="checkbox"]:checked + .checkmark::after {
            content: '✓';
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            color: white;
            font-weight: bold;
            font-size: 12px;
        }
        
        .processing-panel {
            background: #f8f9fa;
            border-radius: 15px;
            padding: 2rem;
        }
        
        .processing-steps {
            display: flex;
            flex-direction: column;
            gap: 1rem;
        }
        
        .step-item {
            display: flex;
            align-items: center;
            gap: 1rem;
            padding: 1rem;
            background: white;
            border-radius: 10px;
            box-shadow: 0 2px 5px rgba(0, 0, 0, 0.1);
            transition: all 0.3s ease;
        }
        
        .step-item.processing {
            border-left: 4px solid #667eea;
        }
        
        .step-item.completed {
            border-left: 4px solid #4ecdc4;
        }
        
        .step-item.error {
            border-left: 4px solid #ff6b6b;
        }
        
        .step-icon {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: linear-gradient(45deg, #667eea, #764ba2);
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-size: 1.2rem;
        }
        
        .step-content {
            flex: 1;
        }
        
        .step-content h3 {
            margin: 0 0 0.25rem 0;
            color: #333;
            font-weight: 600;
        }
        
        .step-content p {
            margin: 0;
            color: #666;
            font-size: 0.9rem;
        }
        
        .step-status {
            font-size: 1.2rem;
        }
        
        .video-result {
            text-align: center;
        }
        
        .video-result video {
            max-width: 100%;
            height: auto;
            border-radius: 15px;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
            margin-bottom: 1rem;
        }
        
        .video-actions {
            display: flex;
            justify-content: center;
            gap: 1rem;
        }
        
        .result-text {
            color: #333;
            font-weight: 500;
            line-height: 1.6;
            white-space: pre-wrap;
        }
        
        .placeholder {
            color: #666;
            font-style: italic;
            margin: 0;
        }

        .neon-checkbox {
            color: #00f2fe;
            text-shadow: 0 0 5px rgba(0, 242, 254, 0.5);
            font-weight: 600 !important;
        }

        .neon-checkbox .checkmark {
            border-color: #00f2fe !important;
            box-shadow: 0 0 10px rgba(0, 242, 254, 0.3);
        }

        .neon-checkbox input[type="checkbox"]:checked + .checkmark {
            background: #00f2fe !important;
        }
    `;
    document.head.appendChild(style);
});
