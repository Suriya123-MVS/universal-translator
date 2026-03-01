class APITester {
    constructor() {
        this.socket = null;
        this.messageCounter = 1;

        // UI Elements
        this.btnConnect = document.getElementById('btnConnect');
        this.btnConfig = document.getElementById('btnConfig');
        this.btnSend = document.getElementById('btnSend');
        this.btnClear = document.getElementById('btnClear');
        this.configLang = document.getElementById('configLang');
        this.testInput = document.getElementById('testInput');
        this.logWindow = document.getElementById('logWindow');

        this.init();
    }

    init() {
        this.btnConnect.addEventListener('click', () => {
            if (this.socket && this.socket.readyState === WebSocket.OPEN) {
                this.disconnect();
            } else {
                this.connect();
            }
        });

        this.btnConfig.addEventListener('click', () => this.sendConfig());
        this.btnSend.addEventListener('click', () => this.sendTranslationRequest());
        this.btnClear.addEventListener('click', () => {
            this.logWindow.innerHTML = '';
            this.log('Logs cleared.', 'sys');
        });

        this.testInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.sendTranslationRequest();
        });
    }

    connect() {
        this.log('Attempting connection...', 'sys');
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const url = `${protocol}//${window.location.host}/ws/api/translate/`;
        
        this.socket = new WebSocket(url);

        this.socket.onopen = () => {
            this.log('WebSocket Connection Opened.', 'sys');
            
            // Update UI State
            this.btnConnect.textContent = "Disconnect Socket";
            this.btnConnect.style.background = "#ef4444";
            this.btnConnect.style.borderColor = "#ef4444";
            
            this.btnConfig.style.display = "block";
            this.btnSend.disabled = false;
        };

        this.socket.onmessage = (e) => {
            try {
                const data = JSON.parse(e.data);
                this.log(JSON.stringify(data, null, 2), 'recv');
            } catch (err) {
                this.log(e.data, 'recv');
            }
        };

        this.socket.onerror = (e) => {
            this.log('WebSocket Error Occurred.', 'err');
        };

        this.socket.onclose = () => {
            this.log('WebSocket Connection Closed.', 'sys');
            
            // Reset UI State
            this.btnConnect.textContent = "Connect Socket";
            this.btnConnect.style.background = "var(--bg-dark)";
            this.btnConnect.style.borderColor = "var(--primary)";
            
            this.btnConfig.style.display = "none";
            this.btnSend.disabled = true;
            this.socket = null;
        };
    }

    disconnect() {
        if (this.socket) {
            this.socket.close();
        }
    }

    sendConfig() {
        const lang = this.configLang.value;
        const payload = {
            type: 'config',
            source_lang: 'auto',
            target_lang: lang
        };
        this.sendPayload(payload);
    }

    sendTranslationRequest() {
        const text = this.testInput.value.trim();
        if (!text) return;

        const payload = {
            type: 'translate',
            id: `req_${this.messageCounter++}`,
            text: text
        };
        
        this.sendPayload(payload);
        this.testInput.value = ''; // Clear input
    }

    sendPayload(payload) {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            const jsonStr = JSON.stringify(payload, null, 2);
            this.socket.send(jsonStr);
            this.log(jsonStr, 'sent');
        } else {
            this.log('Cannot send. Socket is not open.', 'err');
        }
    }

    log(message, type) {
        const entry = document.createElement('div');
        entry.className = `log-entry log-${type}`;
        
        const timestamp = new Date().toLocaleTimeString();
        let prefix = '';
        if (type === 'sent') prefix = '↑ SENT: ';
        else if (type === 'recv') prefix = '↓ RECV: ';
        else if (type === 'err') prefix = '⚠ ERROR: ';
        
        // Format as <pre> if it's formatted JSON, otherwise standard text
        if (message.includes('\n')) {
            entry.innerHTML = `[${timestamp}] ${prefix}<pre style="margin:5px 0 0 20px; font-family:inherit;">${this.escapeHTML(message)}</pre>`;
        } else {
            entry.innerHTML = `[${timestamp}] ${prefix}${this.escapeHTML(message)}`;
        }

        this.logWindow.appendChild(entry);
        this.logWindow.scrollTop = this.logWindow.scrollHeight;
    }

    escapeHTML(str) {
        return str.replace(/[&<>'"]/g, 
            tag => ({
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                "'": '&#39;',
                '"': '&quot;'
            }[tag] || tag)
        );
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.apiTester = new APITester();
});
