class CoSyncWorkspace {
    constructor() {
        this.workspaceId = document.getElementById('wsIdDisplay').textContent.trim();
        this.socket = null;
        this.userLang = document.getElementById('userLanguage').value;
        this.userName = 'User_' + Math.floor(Math.random() * 1000);

        // UI Elements
        this.editor = document.getElementById('sharedEditor');
        this.chatInput = document.getElementById('chatInput');
        this.chatMessages = document.getElementById('chatMessages');
        this.sendBtn = document.getElementById('sendBtn');
        this.langSelect = document.getElementById('userLanguage');
        this.connStatus = document.getElementById('connectionStatus');
        this.editorStatus = document.getElementById('editorStatus');

        this.syncTimeout = null;
        this.init();
    }

    init() {
        this.connect();

        this.sendBtn.addEventListener('click', () => this.sendMessage());
        this.chatInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.sendMessage();
        });

        this.langSelect.addEventListener('change', () => {
            this.userLang = this.langSelect.value;
            this.updateLanguage();
        });

        this.editor.addEventListener('input', () => {
            this.editorStatus.textContent = 'Saving changes...';
            clearTimeout(this.syncTimeout);
            this.syncTimeout = setTimeout(() => this.syncDocument(), 500);
        });
    }

    connect() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const url = `${protocol}//${window.location.host}/ws/workspace/${this.workspaceId}/`;

        this.socket = new WebSocket(url);

        this.socket.onopen = () => {
            console.log("CoSync connected");
            this.connStatus.style.background = '#4ade80';
            this.connStatus.style.boxShadow = '0 0 10px #4ade80';
            this.updateLanguage();
        };

        this.socket.onmessage = (e) => {
            const data = JSON.parse(e.data);
            this.handleMessage(data);
        };

        this.socket.onclose = () => {
            console.log("CoSync disconnected");
            this.connStatus.style.background = '#ef4444';
            this.connStatus.style.boxShadow = '0 0 10px #ef4444';
            // Reconnect logic
            setTimeout(() => this.connect(), 3000);
        };
    }

    updateLanguage() {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                type: 'join',
                language: this.userLang,
                username: this.userName
            }));
        }
    }

    sendMessage() {
        const msg = this.chatInput.value.trim();
        if (msg && this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                type: 'chat',
                message: msg,
                sender: this.userName
            }));
            this.chatInput.value = '';
        }
    }

    syncDocument() {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify({
                type: 'doc_edit',
                content: this.editor.value
            }));
            this.editorStatus.textContent = 'All changes synced';
        }
    }

    handleMessage(data) {
        switch (data.type) {
            case 'chat':
                this.appendChatMessage(data);
                break;
            case 'doc_sync':
                // Update editor but preserve cursor if possible
                const start = this.editor.selectionStart;
                const end = this.editor.selectionEnd;
                this.editor.value = data.content;
                this.editor.setSelectionRange(start, end);
                break;
            case 'status':
                console.log("Status:", data.message);
                break;
        }
    }

    appendChatMessage(data) {
        const isMine = data.sender === this.userName;
        const msgDiv = document.createElement('div');
        msgDiv.className = `message ${isMine ? 'mine' : ''}`;

        let hint = '';
        if (data.original !== data.message) {
            hint = `<span class="translation-hint">Auto-translated from original</span>`;
        }

        msgDiv.innerHTML = `
            <div class="sender">${isMine ? 'You' : data.sender}</div>
            <div class="content">${data.message}</div>
            ${hint}
        `;

        this.chatMessages.appendChild(msgDiv);
        this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.workspace = new CoSyncWorkspace();
});
