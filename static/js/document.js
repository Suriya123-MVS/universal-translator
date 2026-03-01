// Real-Time Document Translation — WebSocket Client

class DocumentTranslator {
    constructor() {
        this.uploadedFiles = [];
        this.ws = null;
        this.lastDocxUrl = null;
        this._translatedLines = [];
        this.initializeElements();
        this.bindEvents();
    }

    initializeElements() {
        this.uploadArea = document.getElementById('uploadArea');
        this.fileInput = document.getElementById('fileInput');
        this.sourceLanguage = document.getElementById('sourceLanguage');
        this.targetLanguage = document.getElementById('targetLanguage');
        this.processBtn = document.getElementById('processDocument');
        this.extractedBox = document.getElementById('extractedText');
        this.translatedBox = document.getElementById('translatedText');
        this.copyBtn = document.getElementById('copyText');
        this.downloadTxtBtn = document.getElementById('downloadText');
        this.downloadDocxBtn = document.getElementById('downloadDocx');
        this.filePreview = document.getElementById('filePreview');
        this.filesList = document.getElementById('filesList');
        this.liveProgress = document.getElementById('liveProgress');
        this.liveBar = document.getElementById('liveBar');
        this.progressCounter = document.getElementById('progressCounter');
        // status stepper
        this.statusStepper = document.getElementById('statusStepper');
    }

    bindEvents() {
        this.uploadArea.addEventListener('click', () => this.fileInput.click());
        this.fileInput.addEventListener('change', (e) => this.handleFileSelect(e));
        this.uploadArea.addEventListener('dragover', (e) => { e.preventDefault(); this.uploadArea.classList.add('drag-over'); });
        this.uploadArea.addEventListener('dragleave', (e) => { e.preventDefault(); this.uploadArea.classList.remove('drag-over'); });
        this.uploadArea.addEventListener('drop', (e) => { e.preventDefault(); this.uploadArea.classList.remove('drag-over'); this.handleFiles(Array.from(e.dataTransfer.files)); });
        this.processBtn.addEventListener('click', () => this.processDocument());
        this.copyBtn.addEventListener('click', () => this.copyText());
        this.downloadTxtBtn.addEventListener('click', () => this.downloadText());
        if (this.downloadDocxBtn) this.downloadDocxBtn.addEventListener('click', () => this.downloadDocx());
    }

    handleFileSelect(e) { this.handleFiles(Array.from(e.target.files)); }

    handleFiles(files) {
        const validExts = ['.pdf', '.docx', '.txt'];
        const valid = files.filter(f => validExts.some(ext => f.name.toLowerCase().endsWith(ext)));
        if (!valid.length) { this.showError('Please select PDF, DOCX, or TXT files only'); return; }
        this.uploadedFiles.push(...valid);
        this.displayFiles();
        this.showSuccess(`${valid.length} file(s) ready!`);
    }

    displayFiles() {
        this.filePreview.style.display = 'block';
        this.filesList.innerHTML = '';
        this.uploadedFiles.forEach((file, i) => {
            const ext = file.name.split('.').pop().toLowerCase();
            const icon = ext === 'pdf' ? 'fa-file-pdf' : ext === 'docx' ? 'fa-file-word' : 'fa-file-alt';
            const div = document.createElement('div');
            div.style.cssText = 'display:flex;align-items:center;gap:10px;padding:10px;background:#f8f9fa;border-radius:8px;margin-bottom:8px;';
            div.innerHTML = `
                <i class="fas ${icon}" style="font-size:1.4rem;color:#667eea;"></i>
                <span style="flex:1;font-weight:500;">${file.name}</span>
                <span style="color:#888;font-size:0.85rem;">${(file.size / 1024).toFixed(1)} KB</span>
                <button onclick="window.documentTranslator.removeFile(${i})"
                    style="background:none;border:none;color:#ff6b6b;cursor:pointer;font-size:1rem;">
                    <i class="fas fa-times"></i></button>`;
            this.filesList.appendChild(div);
        });
    }

    removeFile(i) {
        this.uploadedFiles.splice(i, 1);
        if (!this.uploadedFiles.length) this.filePreview.style.display = 'none';
        else this.displayFiles();
    }

    setStep(id, status) {
        const el = document.getElementById(`step-${id}`);
        if (!el) return;
        if (this.statusStepper) this.statusStepper.style.display = 'block';
        el.className = `status-step ${status}`;
    }

    async processDocument() {
        if (!this.uploadedFiles.length) { this.showError('Upload a file first'); return; }

        this.processBtn.disabled = true;
        this.processBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Uploading…';

        // Reset UI
        this.extractedBox.innerHTML = '';
        this.translatedBox.innerHTML = '';
        this._translatedLines = [];
        if (this.downloadDocxBtn) this.downloadDocxBtn.style.display = 'none';
        if (this.liveProgress) this.liveProgress.style.display = 'none';
        ['uploading', 'extracting', 'translating', 'reconstructing', 'completed'].forEach(s => this.setStep(s, ''));

        const sourceLang = this.sourceLanguage.value || 'auto';
        const targetLang = this.targetLanguage.value || 'en';

        try {
            for (const file of this.uploadedFiles) {
                this.setStep('uploading', 'active');

                // ── 1. Upload file via REST → get job_id and file_path ──
                const formData = new FormData();
                formData.append('file', file);
                formData.append('source_language', sourceLang);
                formData.append('target_language', targetLang);

                const resp = await fetch('/api/upload-document/', { method: 'POST', body: formData });
                const meta = await resp.json();

                if (meta.error) { this.showError(meta.error); continue; }

                this.setStep('uploading', 'completed');
                this.setStep('extracting', 'active');

                this.processBtn.innerHTML = '<i class="fas fa-circle-notch fa-spin"></i> Translating live…';

                // ── 2. Open WebSocket and stream ──
                await this.streamViaWebSocket(meta.job_id, meta.file_path, meta.source_lang, meta.target_lang);
            }
        } catch (err) {
            console.error(err);
            this.showError('Processing failed. Please try again.');
        } finally {
            this.processBtn.disabled = false;
            this.processBtn.innerHTML = '<i class="fas fa-cogs"></i> Process Document';
        }
    }

    streamViaWebSocket(jobId, filePath, sourceLang, targetLang) {
        return new Promise((resolve, reject) => {
            const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const wsUrl = `${proto}//${window.location.host}/ws/doc/${jobId}/`;
            this.ws = new WebSocket(wsUrl);

            this.ws.onopen = () => {
                this.ws.send(JSON.stringify({
                    file_path: filePath,
                    source_lang: sourceLang,
                    target_lang: targetLang,
                }));
            };

            this.ws.onmessage = (event) => {
                const msg = JSON.parse(event.data);
                this.handleWsMessage(msg);
                if (msg.type === 'done' || msg.type === 'error') {
                    this.ws.close();
                    resolve();
                }
            };

            this.ws.onerror = (e) => {
                this.showError('WebSocket connection error.');
                reject(e);
            };

            this.ws.onclose = () => resolve();
        });
    }

    handleWsMessage(msg) {
        if (msg.type === 'extracted') {
            // Show live progress bar on first item
            if (msg.index === 0) {
                if (this.liveProgress) this.liveProgress.style.display = 'block';
                this.extractedBox.innerHTML = '';
                this.translatedBox.innerHTML = '';
            }
            // Append extracted paragraph with fade-in
            this._appendLine(this.extractedBox, msg.text, msg.style);
            this._updateProgress(msg.index + 1, msg.total, 'extracting');

        } else if (msg.type === 'translated') {
            this._appendLine(this.translatedBox, msg.text, msg.style);
            this._translatedLines.push(msg.text);
            this._updateProgress(msg.index + 1, msg.total, 'translating');

        } else if (msg.type === 'done') {
            this._updateProgress(msg.total, msg.total, 'done');
            this.setStep('translating', 'completed');
            this.setStep('reconstructing', 'completed');
            this.setStep('completed', 'active');
            if (this.liveProgress) {
                // Replace spinner with checkmark
                this.liveProgress.querySelector('span').innerHTML =
                    '<i class="fas fa-check-circle" style="color:#28a745;"></i> Translation complete!';
                const spinIcon = this.liveProgress.querySelector('.fa-spin');
                if (spinIcon) spinIcon.classList.remove('fa-spin');
            }
            if (msg.docx_url) {
                this.lastDocxUrl = msg.docx_url;
                if (this.downloadDocxBtn) this.downloadDocxBtn.style.display = 'inline-block';
            }
            this.showSuccess('Document translated successfully!');

        } else if (msg.type === 'error') {
            this.showError(msg.message || 'Translation error');
        }
    }

    _appendLine(container, text, style) {
        const p = document.createElement('p');
        p.textContent = text;
        p.style.cssText = 'margin:0 0 6px 0; padding:4px 0; border-bottom:1px solid #eee; animation:fadeIn 0.3s ease;';
        if (style && (style.includes('Heading') || style.includes('heading'))) {
            p.style.fontWeight = '700';
            const level = parseInt(style.replace(/\D/g, '')) || 1;
            p.style.fontSize = level === 1 ? '1.2rem' : level === 2 ? '1.1rem' : '1rem';
            p.style.color = '#333';
            p.style.borderBottom = '2px solid #667eea';
            p.style.marginBottom = '10px';
        }
        container.appendChild(p);
        container.scrollTop = container.scrollHeight;
        // Inject keyframe if not yet present
        if (!document.getElementById('fadeInStyle')) {
            const s = document.createElement('style');
            s.id = 'fadeInStyle';
            s.textContent = '@keyframes fadeIn { from{opacity:0;transform:translateY(4px)} to{opacity:1;transform:none} }';
            document.head.appendChild(s);
        }
    }

    _updateProgress(done, total, phase) {
        if (this.progressCounter) this.progressCounter.textContent = `${done} / ${total} paragraphs`;
        if (this.liveBar) this.liveBar.style.width = `${Math.round((done / total) * 100)}%`;
        if (phase === 'extracting') {
            this.setStep('extracting', 'active');
        } else if (phase === 'translating') {
            this.setStep('extracting', 'completed');
            this.setStep('translating', 'active');
        } else if (phase === 'done') {
            this.setStep('extracting', 'completed');
            this.setStep('translating', 'completed');
            this.setStep('reconstructing', 'active');
        }
    }

    // ── Utility actions ──────────────────────────────────────
    copyText() {
        const text = this._translatedLines.join('\n');
        if (!text) { this.showError('Nothing to copy yet.'); return; }
        navigator.clipboard.writeText(text)
            .then(() => this.showSuccess('Translation copied!'))
            .catch(() => this.showError('Copy failed'));
    }

    downloadText() {
        const text = this._translatedLines.join('\n');
        if (!text) { this.showError('Nothing to download yet.'); return; }
        const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a'); a.href = url; a.download = 'translation.txt';
        a.click(); URL.revokeObjectURL(url);
        this.showSuccess('Downloaded as TXT!');
    }

    downloadDocx() {
        if (!this.lastDocxUrl) { this.showError('DOCX not ready yet.'); return; }
        const a = document.createElement('a');
        a.href = this.lastDocxUrl; a.download = 'translated_document.docx';
        document.body.appendChild(a); a.click(); document.body.removeChild(a);
        this.showSuccess('Downloading DOCX…');
    }

    showSuccess(msg) { this.showNotification(msg, 'success'); }
    showError(msg) { this.showNotification(msg, 'error'); }

    showNotification(message, type) {
        document.querySelectorAll('.notification').forEach(n => n.remove());
        const n = document.createElement('div');
        n.className = `notification notification-${type}`;
        n.innerHTML = `<div style="display:flex;align-items:center;gap:8px;">
            <i class="fas fa-${type === 'success' ? 'check-circle' : 'exclamation-circle'}"></i>
            <span>${message}</span></div>`;
        n.style.cssText = `position:fixed;top:20px;right:20px;background:${type === 'success' ? '#4ecdc4' : '#ff6b6b'};
            color:white;padding:1rem 1.5rem;border-radius:10px;box-shadow:0 4px 15px rgba(0,0,0,.2);z-index:10000;`;
        document.body.appendChild(n);
        setTimeout(() => n.remove(), 4500);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.documentTranslator = new DocumentTranslator();
});
