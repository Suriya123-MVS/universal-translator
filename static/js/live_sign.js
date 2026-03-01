class LiveSignDetection {
    constructor() {
        this.socket = null;
        this.videoElement = document.getElementById('input_video');
        this.canvasElement = document.getElementById('output_canvas');
        this.canvasCtx = this.canvasElement.getContext('2d');

        this.statusDot = document.getElementById('statusDot');
        this.statusText = document.getElementById('statusText');
        this.loadingText = document.getElementById('loading-text');

        this.targetLang = document.getElementById('targetLang');
        this.originalText = document.getElementById('originalText');
        this.translatedText = document.getElementById('translatedText');

        // Word Builder Elements
        this.wordDisplay = document.getElementById('wordDisplay');
        this.spellStatus = document.getElementById('spell-status');
        this.btnSpace = document.getElementById('btnSpace');
        this.btnClearWord = document.getElementById('btnClearWord');
        this.btnTranslateWord = document.getElementById('btnTranslateWord');

        // State
        this.sentimentIcon = document.getElementById('sentimentIcon');
        this.sentimentText = document.getElementById('sentimentText');
        this.sentimentBadge = document.getElementById('sentimentBadge');

        // State
        this.currentWord = "";
        this.lastDetectedLetter = null;
        this.letterStabilityCounter = 0;
        this.REQUIRED_STABILITY = 10; // Frames to hold to lock in a letter
        this.lastSendTime = 0;

        // Multi-modal data buffer
        this.latestFaceLandmarks = null;
        this.latestHandLandmarks = null;

        this.initSocket();
        this.initMediaPipe();
        this.initUI();
    }

    initUI() {
        this.targetLang.addEventListener('change', () => this.sendConfig());

        this.btnSpace.addEventListener('click', () => {
            this.currentWord += " ";
            this.updateWordDisplay();
        });

        this.btnClearWord.addEventListener('click', () => {
            this.currentWord = "";
            this.updateWordDisplay();
            this.translatedText.textContent = "";
        });

        this.btnTranslateWord.addEventListener('click', () => {
            this.requestWordTranslation();
        });
    }

    initSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const url = `${protocol}//${window.location.host}/ws/sign-detect/`;

        this.socket = new WebSocket(url);

        this.socket.onopen = () => {
            this.statusDot.classList.add('online');
            this.statusText.textContent = "Server Connected";
            this.sendConfig();
        };

        this.socket.onmessage = (e) => {
            const data = JSON.parse(e.data);
            if (data.type === 'translation') {
                this.handleIncomingGesture(data.original);

                // Update sentiment if provided
                if (data.sentiment) {
                    this.updateSentimentUI(data.sentiment);
                }

                // Show raw detection in the bottom box for feedback
                this.originalText.textContent = `Current Gesture: ${data.original}`;
            } else if (data.type === 'word_translation') {
                this.translatedText.textContent = data.translated;
            }
        };

        this.socket.onclose = () => {
            this.statusDot.classList.remove('online');
            this.statusText.textContent = "Disconnected. Retrying...";
            setTimeout(() => this.initSocket(), 3000);
        };
    }

    updateSentimentUI(sentiment) {
        this.sentimentText.textContent = sentiment;
        const iconMap = {
            'Neutral': 'fa-smile',
            'Happy': 'fa-laugh-beam',
            'Surprised': 'fa-surprise',
            'Concentrated': 'fa-face-tired',
            'Pain/Distress': 'fa-face-frown-open',
            'Questioning': 'fa-question-circle'
        };

        const iconClass = iconMap[sentiment] || 'fa-meh';
        this.sentimentIcon.className = `fas ${iconClass}`;

        // Pulse color
        this.sentimentBadge.style.color = "#10b981";
        setTimeout(() => this.sentimentBadge.style.color = "#f59e0b", 300);
    }

    handleIncomingGesture(letter) {
        // Logic to "lock in" a letter to the word builder if held stable
        if (letter === this.lastDetectedLetter) {
            this.letterStabilityCounter++;

            // Visual feedback of progress
            const progress = (this.letterStabilityCounter / this.REQUIRED_STABILITY) * 100;
            this.spellStatus.textContent = `Locking in "${letter}"... ${Math.round(progress)}%`;

            if (this.letterStabilityCounter === this.REQUIRED_STABILITY) {
                this.addLetterToWord(letter);
                this.spellStatus.textContent = `Added "${letter}"!`;
            }
        } else {
            this.lastDetectedLetter = letter;
            this.letterStabilityCounter = 0;
            this.spellStatus.textContent = `Detecting: ${letter}...`;
        }
    }

    addLetterToWord(letter) {
        // Only add single character results to spelling
        const char = (letter.length === 1) ? letter : "";
        if (char) {
            this.currentWord += char;
            this.updateWordDisplay();
        }
    }

    updateWordDisplay() {
        this.wordDisplay.textContent = this.currentWord;
    }

    requestWordTranslation() {
        if (!this.currentWord.trim()) return;

        this.spellStatus.textContent = "Translating sentence...";
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                type: 'translate_full',
                text: this.currentWord,
                target_lang: this.targetLang.value
            }));
        }
    }

    sendConfig() {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                type: 'config',
                target_lang: this.targetLang.value
            }));
        }
    }

    initMediaPipe() {
        // --- Hands ---
        const hands = new Hands({
            locateFile: (file) => {
                return `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`;
            }
        });
        hands.setOptions({
            maxNumHands: 1,
            modelComplexity: 1,
            minDetectionConfidence: 0.5,
            minTrackingConfidence: 0.5
        });
        hands.onResults((results) => {
            this.latestHandLandmarks = results.multiHandLandmarks;
            this.drawAndStream(results.image);
        });

        // --- Face Mesh ---
        const faceMesh = new FaceMesh({
            locateFile: (file) => {
                return `https://cdn.jsdelivr.net/npm/@mediapipe/face_mesh/${file}`;
            }
        });
        faceMesh.setOptions({
            maxNumFaces: 1,
            refineLandmarks: true,
            minDetectionConfidence: 0.5,
            minTrackingConfidence: 0.5
        });
        faceMesh.onResults((results) => {
            this.latestFaceLandmarks = results.multiFaceLandmarks;
        });

        const camera = new Camera(this.videoElement, {
            onFrame: async () => {
                await hands.send({ image: this.videoElement });
                await faceMesh.send({ image: this.videoElement });
            },
            width: 1280,
            height: 720
        });

        camera.start().then(() => {
            this.loadingText.style.display = 'none';
        });
    }

    drawAndStream(image) {
        this.canvasCtx.save();
        this.canvasCtx.clearRect(0, 0, this.canvasElement.width, this.canvasElement.height);
        this.canvasCtx.drawImage(image, 0, 0, this.canvasElement.width, this.canvasElement.height);

        // Draw Hands
        if (this.latestHandLandmarks) {
            for (const landmarks of this.latestHandLandmarks) {
                drawConnectors(this.canvasCtx, landmarks, HAND_CONNECTIONS,
                    { color: '#00FF00', lineWidth: 5 });
                drawLandmarks(this.canvasCtx, landmarks, { color: '#FF0000', lineWidth: 2 });
            }
        }

        // Draw Face
        if (this.latestFaceLandmarks) {
            for (const landmarks of this.latestFaceLandmarks) {
                drawConnectors(this.canvasCtx, landmarks, FACEMESH_TESSELATION,
                    { color: '#C0C0C070', lineWidth: 1 });
            }
        }
        this.canvasCtx.restore();

        // Stream Data
        const now = Date.now();
        if (now - this.lastSendTime > 100) {
            this.lastSendTime = now;

            if (this.socket && this.socket.readyState === WebSocket.OPEN) {
                const payload = {
                    type: 'landmarks',
                    hands: this.latestHandLandmarks || [],
                    face: this.latestFaceLandmarks ? this.latestFaceLandmarks[0] : []
                };

                if (payload.hands.length > 0 || payload.face.length > 0) {
                    this.socket.send(JSON.stringify(payload));
                }
            }
        }

        // Stability reset if no hand
        if (!this.latestHandLandmarks || this.latestHandLandmarks.length === 0) {
            this.lastDetectedLetter = null;
            this.letterStabilityCounter = 0;
            // Only update status if we don't have a stable lock-in message
            if (!this.spellStatus.textContent.includes('Added')) {
                this.spellStatus.textContent = "No hand detected";
            }
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.signApp = new LiveSignDetection();
});
