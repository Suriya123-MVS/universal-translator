class AR3DRenderer {
    constructor(containerId) {
        this.container = document.getElementById(containerId);
        this.scene = new THREE.Scene();
        this.camera = new THREE.PerspectiveCamera(75, window.innerWidth / window.innerHeight, 0.1, 1000);
        this.renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });

        this.renderer.setSize(this.container.clientWidth, this.container.clientHeight);
        this.renderer.setPixelRatio(window.devicePixelRatio);
        this.container.appendChild(this.renderer.domElement);

        // Lighting
        const ambientLight = new THREE.AmbientLight(0xffffff, 0.7);
        this.scene.add(ambientLight);
        const pointLight = new THREE.PointLight(0xffffff, 0.8);
        pointLight.position.set(5, 5, 5);
        this.scene.add(pointLight);

        this.camera.position.z = 5;

        // Face Mesh for Spatial Subtitles
        this.faceMesh = new FaceMesh({
            locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/face_mesh/${file}`
        });
        this.faceMesh.setOptions({ maxNumFaces: 3, refineLandmarks: true, minDetectionConfidence: 0.5 });
        this.faceMesh.onResults((results) => this.onFaceResults(results));

        // Hands for Interaction
        this.hands = new Hands({
            locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`
        });
        this.hands.setOptions({ maxNumHands: 2, modelComplexity: 1, minDetectionConfidence: 0.5, minTrackingConfidence: 0.5 });
        this.hands.onResults((results) => this.onHandResults(results));

        this.faceLandmarks = [];
        this.handLandmarks = [];
        this.holograms = new Map(); // Map of result ID to 3D object
        this.grabbedObject = null;
        this.lastHandPos = null;

        this.animate();
        window.addEventListener('resize', () => this.onResize());
    }

    onResize() {
        const width = this.container.clientWidth;
        const height = this.container.clientHeight;
        this.renderer.setSize(width, height);
        this.camera.aspect = width / height;
        this.camera.updateProjectionMatrix();
    }

    async updateSpatialTracking(videoElement) {
        if (this.faceMesh) await this.faceMesh.send({ image: videoElement });
        if (this.hands) await this.hands.send({ image: videoElement });
    }

    onFaceResults(results) { this.faceLandmarks = results.multiFaceLandmarks || []; }
    onHandResults(results) { this.handLandmarks = results.multiHandLandmarks || []; }

    animate() {
        requestAnimationFrame(() => this.animate());

        const time = Date.now() * 0.002;
        this.holograms.forEach((obj, id) => {
            if (this.grabbedObject !== obj) {
                obj.position.y += Math.sin(time + id.length) * 0.001;
            }
        });

        // 🧤 Process Hand Interactions
        this.processHandInteractions();

        this.renderer.render(this.scene, this.camera);
    }

    processHandInteractions() {
        if (this.handLandmarks.length === 0) {
            if (this.grabbedObject) {
                this.grabbedObject.material.color.setHex(0xffffff);
                this.grabbedObject = null;
            }
            return;
        }

        const hand = this.handLandmarks[0];
        const indexTip = hand[8];
        const thumbTip = hand[4];

        // Map hand to 3D world space
        const hx = (indexTip.x * 10 - 5);
        const hy = -(indexTip.y * 10 - 5);

        // 1. Pinch Detection
        const pinchDist = Math.hypot(indexTip.x - thumbTip.x, indexTip.y - thumbTip.y);
        const isPinching = pinchDist < 0.05;

        // 2. Proximity & Dragging
        let closestObj = null;
        let minDist = 1.0;

        this.holograms.forEach((obj) => {
            const dist = Math.hypot(obj.position.x - hx, obj.position.y - hy);

            // Visual Feedback: Glow on proximity
            if (dist < 0.8) {
                obj.material.emissive = new THREE.Color(0x333333);
                if (dist < minDist) {
                    minDist = dist;
                    closestObj = obj;
                }
            } else {
                obj.material.emissive = new THREE.Color(0x000000);
            }
        });

        if (isPinching) {
            if (!this.grabbedObject && closestObj) {
                this.grabbedObject = closestObj;
                this.grabbedObject.material.color.setHex(0xffff00); // Highlight grabbed
            }

            if (this.grabbedObject) {
                this.grabbedObject.position.x = hx;
                this.grabbedObject.position.y = hy;

                // 3. Toss Detection
                if (this.lastHandPos) {
                    const dx = hx - this.lastHandPos.x;
                    if (Math.abs(dx) > 0.5) { // Rapid horizontal movement
                        this.tossObject(this.grabbedObject, dx > 0 ? 'right' : 'left');
                    }
                }
            }
        } else {
            if (this.grabbedObject) {
                this.grabbedObject.material.color.setHex(0xffffff);
                this.grabbedObject = null;
            }
        }

        this.lastHandPos = { x: hx, y: hy };
    }

    tossObject(obj, direction) {
        // Animation for tossing away
        const targetX = direction === 'right' ? 15 : -15;
        const startX = obj.position.x;

        let progress = 0;
        const anim = () => {
            progress += 0.05;
            obj.position.x = THREE.MathUtils.lerp(startX, targetX, progress);
            obj.rotation.z += 0.2;
            obj.scale.multiplyScalar(0.9);

            if (progress < 1) {
                requestAnimationFrame(anim);
            } else {
                this.scene.remove(obj);
                // Trigger notification in main JS (via custom event)
                window.dispatchEvent(new CustomEvent('ar-toss-save', { detail: { text: obj.userData.text } }));
            }
        };
        anim();
        this.grabbedObject = null;
    }

    createHologram(id, text, x, y, width, height, color = '#ff00ff') {
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        canvas.width = 512;
        canvas.height = 128;

        const gradient = ctx.createLinearGradient(0, 0, canvas.width, 0);
        gradient.addColorStop(0, 'rgba(255, 255, 255, 0.1)');
        gradient.addColorStop(0.5, 'rgba(255, 255, 255, 0.3)');
        gradient.addColorStop(1, 'rgba(255, 255, 255, 0.1)');

        ctx.fillStyle = gradient;
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        // 🟢 Semantic Icons
        const lowerText = text.toLowerCase();
        let icon = '';
        if (lowerText.includes('exit') || lowerText.includes('way out')) icon = '🚪 ';
        if (lowerText.includes('danger') || lowerText.includes('warning') || lowerText.includes('caution')) icon = '⚠️ ';
        if (lowerText.includes('food') || lowerText.includes('eat') || lowerText.includes('restaurant')) icon = '🍴 ';
        if (lowerText.includes('water') || lowerText.includes('drink')) icon = '🚰 ';

        ctx.fillStyle = 'white';
        ctx.font = 'bold 50px Poppins, sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.shadowColor = color;
        ctx.shadowBlur = 10;
        ctx.fillText(`${icon}${text}`, canvas.width / 2, canvas.height / 2);

        const texture = new THREE.CanvasTexture(canvas);
        const material = new THREE.MeshStandardMaterial({
            map: texture,
            transparent: true,
            side: THREE.DoubleSide,
            emissive: 0x000000,
            roughness: 0.3,
            metalness: 0.7
        });

        const geometry = new THREE.PlaneGeometry(width / 100, height / 100);
        const mesh = new THREE.Mesh(geometry, material);
        mesh.userData = { text: text };

        mesh.position.x = (x / this.container.clientWidth) * 10 - 5;
        mesh.position.y = -(y / this.container.clientHeight) * 10 + 5;

        this.scene.add(mesh);
        this.holograms.set(id, mesh);
        return mesh;
    }

    updateHolograms(results) {
        const currentIds = new Set(results.map((_, i) => `ocr_${i}`));
        this.holograms.forEach((obj, id) => {
            if (!currentIds.has(id) && id.startsWith('ocr_') && this.grabbedObject !== obj) {
                this.scene.remove(obj);
                this.holograms.delete(id);
            }
        });

        results.forEach((res, i) => {
            const id = `ocr_${i}`;
            const { bbox, translated_text, text_color } = res;
            if (this.holograms.has(id)) {
                const mesh = this.holograms.get(id);
                if (this.grabbedObject !== mesh) {
                    mesh.position.x = ((bbox.x + bbox.w / 2) / this.container.clientWidth) * 10 - 5;
                    mesh.position.y = -((bbox.y + bbox.h / 2) / this.container.clientHeight) * 10 + 5;
                }
            } else {
                this.createHologram(id, translated_text, bbox.x + bbox.w / 2, bbox.y + bbox.h / 2, bbox.w * 1.5, bbox.h * 2, text_color);
            }
        });
        this.updateFaceSubtitles(results);
    }

    updateFaceSubtitles(results) {
        this.faceLandmarks.forEach((landmarks, i) => {
            const id = `face_${i}`;
            const nose = landmarks[1];
            if (this.holograms.has(id)) {
                const mesh = this.holograms.get(id);
                mesh.position.x = (nose.x * 10 - 5);
                mesh.position.y = -(nose.y * 10 - 5.5);
                mesh.position.z = (1 - nose.z) * 1;
            } else {
                const text = results.length > 0 ? results[0].translated_text : "Scanning...";
                this.createHologram(id, text, nose.x * this.container.clientWidth, nose.y * this.container.clientHeight, 200, 50, '#00ffff');
            }
        });

        const faceIds = new Set(this.faceLandmarks.map((_, i) => `face_${i}`));
        this.holograms.forEach((obj, id) => {
            if (id.startsWith('face_') && !faceIds.has(id)) {
                this.scene.remove(obj);
                this.holograms.delete(id);
            }
        });
    }

    clear() {
        this.holograms.forEach(obj => this.scene.remove(obj));
        this.holograms.clear();
        this.grabbedObject = null;
    }
}
