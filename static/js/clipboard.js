class SharedClipboard {
    constructor() {
        this.socket = null;
        this.textArea = document.getElementById('clipArea');
        this.langSelect = document.getElementById('clipLanguage');
        this.statusDot = document.getElementById('statusDot');
        this.statusText = document.getElementById('statusText');
        this.syncStatus = document.getElementById('syncStatus');
        
        this.userLang = this.langSelect.value;
        this.debounceTimer = null;

        this.init();
    }

    init() {
        this.connect();

        this.langSelect.addEventListener('change', () => {
            this.userLang = this.langSelect.value;
            this.updateConnectionLanguage();
        });

        this.textArea.addEventListener('input', () => {
            this.syncStatus.textContent = "Typing...";
            clearTimeout(this.debounceTimer);
            // We debounce (wait) 500ms after the user stops typing to send the update.
            // This prevents overwhelming the server with every single keystroke.
            this.debounceTimer = setTimeout(() => this.sendUpdate(), 500);
        });
    }

    connect() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const url = `${protocol}//${window.location.host}/ws/clipboard/`;
        
        this.socket = new WebSocket(url);

        this.socket.onopen = () => {
            this.statusDot.classList.add('online');
            this.statusText.textContent = "Live & Synced";
            this.updateConnectionLanguage();
        };

        this.socket.onmessage = (e) => {
            const data = JSON.parse(e.data);
            if (data.type === 'sync') {
                this.textArea.value = data.content;
                this.syncStatus.textContent = "Synced from another device";
                
                // Visual feedback
                this.textArea.style.borderColor = "#10b981";
                setTimeout(() => this.textArea.style.borderColor = "", 1000);
            }
        };

        this.socket.onclose = () => {
            this.statusDot.classList.remove('online');
            this.statusText.textContent = "Disconnected. Retrying...";
            setTimeout(() => this.connect(), 3000);
        };
    }

    updateConnectionLanguage() {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                type: 'join',
                language: this.userLang
            }));
        }
    }

    sendUpdate() {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                type: 'update',
                content: this.textArea.value
            }));
            this.syncStatus.textContent = "Saved to cloud";
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.clipboardApp = new SharedClipboard();
});
