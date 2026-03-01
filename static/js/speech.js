let mediaRecorder;
let audioChunks = [];
let isRecording = false;

const startBtn = document.getElementById("startRecording");
const stopBtn = document.getElementById("stopRecording");
const originalText = document.getElementById("originalText");
const translatedText = document.getElementById("translatedText");

startBtn.onclick = async () => {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(stream);

        audioChunks = [];
        mediaRecorder.ondataavailable = event => audioChunks.push(event.data);

        mediaRecorder.onstop = () => sendAudioToServer();

        mediaRecorder.start();
        isRecording = true;

        startBtn.disabled = true;
        stopBtn.disabled = false;

        document.getElementById("recordingStatus").innerHTML =
            "<span class='status-text'>Recording...</span>";
    } catch (error) {
        alert("Microphone access blocked!");
    }
};

stopBtn.onclick = () => {
    if (mediaRecorder && isRecording) {
        mediaRecorder.stop();
        isRecording = false;

        startBtn.disabled = false;
        stopBtn.disabled = true;

        document.getElementById("recordingStatus").innerHTML =
            "<span class='status-text'>Recording stopped.</span>";
    }
};

async function sendAudioToServer() {
    const blob = new Blob(audioChunks, { type: "audio/webm" });
    const formData = new FormData();
    formData.append("audio_file", blob, "speech.webm");

    const targetLang = document.getElementById("targetLanguage").value;
    const sourceLang = document.getElementById("sourceLanguage") ? document.getElementById("sourceLanguage").value : "auto";

    formData.append("target_language", targetLang);
    formData.append("source_language", sourceLang);

    translatedText.innerHTML = "<p>Processing...</p>";
    originalText.innerHTML = "<p>Processing...</p>";

    try {
        const response = await fetch("/api/translate/", {
            method: "POST",
            body: formData,
        });

        const data = await response.json();

        originalText.innerHTML = `<p>${data.original_text}</p>`;
        translatedText.innerHTML = `<p>${data.translated_text}</p>`;
        if (data.audio_url) {
            const audioControls = document.getElementById("audioControls");
            const translatedAudio = document.getElementById("translatedAudio");
            translatedAudio.src = data.audio_url;
            audioControls.style.display = "block";

            // Update download link
            const downloadLink = document.getElementById("downloadAudioLink");
            if (downloadLink) {
                downloadLink.href = data.audio_url;
            }
        }
    } catch (err) {
        translatedText.innerHTML = "<p>Error occurred</p>";
        console.error(err);
    }
}

const toggleBtn = document.getElementById("toggleAudioUpload");
const uploadSection = document.getElementById("audioUploadSection");
const uploadBtn = document.getElementById("uploadAudioBtn");
const fileInput = document.getElementById("audioFileInput");
const sourceLangSel = document.getElementById("sourceLanguage");
const targetLangSel = document.getElementById("targetLanguage");
const audioControls = document.getElementById("audioControls");
const translatedAudio = document.getElementById("translatedAudio");

toggleBtn.onclick = () => {
    uploadSection.style.display = uploadSection.style.display === "none" ? "block" : "none";
};

uploadBtn.onclick = async () => {
    if (!fileInput.files || !fileInput.files[0]) return;
    const file = fileInput.files[0];
    const formData = new FormData();
    formData.append("file", file);
    const targetLang = targetLangSel ? targetLangSel.value : "en";
    const sourceLang = sourceLangSel ? sourceLangSel.value : "auto";
    formData.append("target_language", targetLang);
    formData.append("source_language", sourceLang);

    translatedText.innerHTML = "<p>Processing...</p>";
    originalText.innerHTML = "<p>Processing...</p>";

    try {
        const upRes = await fetch("/api/upload-audio/", { method: "POST", body: formData });
        const upData = await upRes.json();
        if (!upRes.ok || !upData.audio_path) {
            translatedText.innerHTML = "<p>Upload failed</p>";
            return;
        }

        const procRes = await fetch("/api/process-audio/", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ audio_path: upData.audio_path, target_language: targetLang, source_language: sourceLang })
        });
        const procData = await procRes.json();
        if (!procRes.ok || procData.status !== "success") {
            translatedText.innerHTML = `<p>${procData.error || "Processing failed"}</p>`;
            return;
        }

        originalText.innerHTML = `<p>${procData.original_text}</p>`;
        translatedText.innerHTML = `<p>${procData.translated_text}</p>`;
        if (procData.audio_url) {
            translatedAudio.src = procData.audio_url;
            audioControls.style.display = "block";

            // Update download link
            const downloadLink = document.getElementById("downloadAudioLink");
            if (downloadLink) {
                downloadLink.href = procData.audio_url;
            }
        }
    } catch (err) {
        translatedText.innerHTML = "<p>Error occurred</p>";
        console.error(err);
    }
};

// Export Functions
async function exportText(format) {
    const textElement = document.getElementById("translatedText");
    const text = textElement.innerText;

    if (!text || text === "Translation will appear here..." || text === "Processing..." || text === "Error occurred") {
        alert("No text to export!");
        return;
    }

    try {
        const response = await fetch(`/export/${format}/`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: text })
        });

        if (response.ok) {
            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `translated_text.${format === 'image' ? 'jpg' : format}`;
            document.body.appendChild(a);
            a.click();
            window.URL.revokeObjectURL(url);
            a.remove();
        } else {
            alert("Export failed!");
        }
    } catch (err) {
        console.error(err);
        alert("Error exporting text.");
    }
}

// Audio Actions
function copyAudioLink(btn) {
    const audio = document.getElementById("translatedAudio");
    if (audio && audio.src) {
        const url = new URL(audio.src, window.location.href).href;
        const originalHTML = btn.innerHTML;

        navigator.clipboard.writeText(url).then(() => {
            btn.innerHTML = '<i class="fas fa-check"></i> Copied!';
            btn.style.borderColor = "#28a745";
            btn.style.color = "#28a745";

            setTimeout(() => {
                btn.innerHTML = originalHTML;
                btn.style.borderColor = "";
                btn.style.color = "";
            }, 2000);
        }).catch(err => {
            console.error('Async: Could not copy text: ', err);
            alert("Failed to copy link.");
        });
    } else {
        alert("No audio available to copy.");
    }
}

async function shareAudio(btn) {
    const audio = document.getElementById("translatedAudio");
    if (audio && audio.src) {
        const url = new URL(audio.src, window.location.href).href;
        if (navigator.share) {
            try {
                await navigator.share({
                    title: 'Translated Audio',
                    text: 'Listen to this translation',
                    url: url
                });
            } catch (err) {
                if (err.name !== 'AbortError') {
                    console.error('Share failed:', err);
                }
            }
        } else {
            // Fallback to copy link if share not supported
            copyAudioLink(btn);
        }
    } else {
        alert("No audio available to share.");
    }
}


// New functions and event listeners for export functionality
// (The buttons for these are in the HTML with onclick handlers)


// Play Button Logic
const playBtn = document.getElementById("playAudio");
if (playBtn) {
    playBtn.onclick = () => {
        const audio = document.getElementById("translatedAudio");
        if (audio) {
            audio.play();
        }
    };
}
