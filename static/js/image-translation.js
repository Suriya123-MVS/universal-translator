// static/js/image-translation.js
// Simple robust client-side for uploading images to /api/upload-image/
// Expects JSON { status: "success", extracted_text: "...", translated_text: "..." }

(function () {
    // --- helpers ---
    function qs(id) { return document.getElementById(id); }

    function getCookie(name) {
        // standard Django cookie reading
        const value = `; ${document.cookie}`;
        const parts = value.split(`; ${name}=`);
        if (parts.length === 2) return parts.pop().split(';').shift();
    }

    function setProgress(percent) {
        const bar = qs('progressBar');
        const fill = qs('progressFill');
        if (!bar || !fill) return;
        bar.style.display = percent === 0 ? 'none' : 'block';
        fill.style.width = Math.max(0, Math.min(100, percent)) + '%';
    }

    // --- elements ---
    const imageUploadArea = qs('imageUploadArea');
    const imageInput = qs('imageInput');
    const previewContainer = qs('imagePreviewContainer');
    const previewGrid = qs('imagePreviewGrid');

    const processBtn = qs('processImages');
    const clearSelectionBtn = qs('clearSelection');

    const extractedTextEl = qs('extractedText');
    const translatedTextEl = qs('translatedText');
    const comparisonOriginal = qs('comparisonOriginal');
    const comparisonTranslated = qs('comparisonTranslated');

    const copyExtracted = qs('copyExtracted');
    const copyTranslated = qs('copyTranslated');
    const downloadResults = qs('downloadResults');
    const downloadOriginal = qs('downloadOriginal');
    const clearResults = qs('clearResults');
    const translatedImage = qs('translatedImage');
    const reconstructedPlaceholder = qs('reconstructedPlaceholder');

    let lastTranslatedImageUrl = null;

    let lastFileType = null;

    const tabButtons = document.querySelectorAll('.tab-btn');
    const tabPanes = document.querySelectorAll('.tab-pane');

    let files = [];

    // --- drag + click handlers ---
    imageUploadArea.addEventListener('click', () => imageInput.click());

    imageUploadArea.addEventListener('dragover', e => {
        e.preventDefault();
        imageUploadArea.classList.add('drag-over');
    });

    imageUploadArea.addEventListener('dragleave', e => {
        e.preventDefault();
        imageUploadArea.classList.remove('drag-over');
    });

    imageUploadArea.addEventListener('drop', e => {
        e.preventDefault();
        imageUploadArea.classList.remove('drag-over');
        const dropped = Array.from(e.dataTransfer.files || []);
        handleFiles(dropped);
    });

    imageInput.addEventListener('change', (e) => {
        const chosen = Array.from(e.target.files || []);
        handleFiles(chosen);
    });

    function handleFiles(list) {
        // accept only images
        const imgs = list.filter(f => f.type && f.type.startsWith('image/'));
        if (imgs.length === 0) {
            alert('Please select image files only.');
            return;
        }
        files = files.concat(imgs);
        renderPreviews();
    }

    function renderPreviews() {
        previewGrid.innerHTML = '';
        if (files.length === 0) {
            previewContainer.style.display = 'none';
            return;
        }
        previewContainer.style.display = 'block';

        files.forEach((file, idx) => {
            const url = URL.createObjectURL(file);
            const card = document.createElement('div');
            card.className = 'preview-card';
            card.innerHTML = `
        <img src="${url}" alt="${file.name}">
        <div style="font-size:11px; margin-top:6px; overflow:hidden; text-overflow:ellipsis;">${file.name}</div>
        <div style="margin-top:6px;"><button data-idx="${idx}" class="remove-btn" style="background:#ef4444;color:white;border:0;padding:6px;border-radius:6px;cursor:pointer">Remove</button></div>
      `;
            previewGrid.appendChild(card);
        });

        // attach remove handlers
        previewGrid.querySelectorAll('.remove-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const i = +e.currentTarget.getAttribute('data-idx');
                files.splice(i, 1);
                renderPreviews();
            });
        });
    }

    // --- tabs ---
    tabButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            tabButtons.forEach(b => b.classList.remove('active'));
            tabPanes.forEach(p => p.classList.remove('active'));
            btn.classList.add('active');
            const tab = btn.dataset.tab;
            const pane = document.getElementById(tab + 'Tab');
            if (pane) pane.classList.add('active');
        });
    });

    // --- processing ---
    async function postImage(file, idx) {
        // send single-file form to /api/upload-image/
        const fd = new FormData();
        fd.append('file', file);
        fd.append('target_language', qs('targetLanguage').value || 'en');
        fd.append('source_language', qs('sourceLanguage').value || 'auto');
        // optional: ocr_language
        if (qs('ocrLanguage')) fd.append('ocr_language', qs('ocrLanguage').value || 'auto');

        const csrftoken = getCookie('csrftoken');

        const resp = await fetch('/api/upload-image/', {
            method: 'POST',
            headers: csrftoken ? { 'X-CSRFToken': csrftoken } : {},
            body: fd
        });

        const json = await resp.json().catch(() => ({}));
        if (!resp.ok) {
            throw new Error(json.error || `Server error ${resp.status}`);
        }
        return json;
    }

    processBtn.addEventListener('click', async () => {
        if (files.length === 0) {
            alert('Please upload at least one image first.');
            return;
        }

        // disable UI while processing
        processBtn.disabled = true;
        clearSelectionBtn.disabled = true;
        setProgress(5);

        try {
            let extractedAll = '';
            let translatedAll = '';

            for (let i = 0; i < files.length; i++) {
                setProgress(5 + Math.round((i / files.length) * 70));
                const file = files[i];
                // post file
                const result = await postImage(file, i);
                // handle server response shape
                if (result && result.status === 'success') {
                    const ex = (result.extracted_text || '').trim();
                    const tr = (result.translated_text || '').trim();
                    extractedAll += `--- ${file.name} ---\n${ex}\n\n`;
                    translatedAll += `--- ${file.name} ---\n${tr}\n\n`;

                    if (result.translated_image_url) {
                        lastTranslatedImageUrl = result.translated_image_url;
                        translatedImage.src = result.translated_image_url;
                        translatedImage.style.display = 'block';
                        reconstructedPlaceholder.style.display = 'none';
                    }
                } else {
                    // if server returns error object
                    const ex = result.extracted_text || result.error || 'No extracted text';
                    const tr = result.translated_text || result.error || 'No translation';
                    extractedAll += `--- ${file.name} ---\n${ex}\n\n`;
                    translatedAll += `--- ${file.name} ---\n${tr}\n\n`;
                }

                // gentle delay for UI feel (optional)
                await new Promise(r => setTimeout(r, 150));
                setProgress(5 + Math.round(((i + 1) / files.length) * 90));
            }

            // update UI
            extractedTextEl.textContent = extractedAll || 'No text extracted.';
            translatedTextEl.textContent = translatedAll || 'No translation.';
            comparisonOriginal.textContent = extractedAll;
            comparisonTranslated.textContent = translatedAll;

            // show translated tab
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
            document.querySelector('[data-tab="reconstructed"]').classList.add('active');
            document.getElementById('reconstructedTab').classList.add('active');

            if (downloadOriginal) {
                downloadOriginal.style.display = 'inline-block';
                lastFileType = 'image';
            }

            setProgress(100);
            setTimeout(() => setProgress(0), 700);
        } catch (err) {
            console.error('Processing error:', err);
            alert('Error while processing images: ' + (err.message || err));
            setProgress(0);
        } finally {
            processBtn.disabled = false;
            clearSelectionBtn.disabled = false;
        }
    });

    // --- copy / download / clear actions ---
    if (copyExtracted) copyExtracted.addEventListener('click', () => {
        navigator.clipboard.writeText(extractedTextEl.textContent || '').then(() => {
            alert('Copied extracted text to clipboard');
        }).catch(() => alert('Copy failed'));
    });

    if (copyTranslated) copyTranslated.addEventListener('click', () => {
        navigator.clipboard.writeText(translatedTextEl.textContent || '').then(() => {
            alert('Copied translated text to clipboard');
        }).catch(() => alert('Copy failed'));
    });

    if (downloadResults) downloadResults.addEventListener('click', () => {
        const content = `EXTRACTED:\n\n${extractedTextEl.textContent}\n\n\nTRANSLATED:\n\n${translatedTextEl.textContent}`;
        const blob = new Blob([content], { type: 'text/plain' });
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = `image_translation_${new Date().toISOString().slice(0, 19).replace(/:/g, '-')}.txt`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        alert('Translation downloaded!');
    });

    async function downloadOriginalFormat() {
        if (!lastTranslatedImageUrl) return;

        const a = document.createElement("a");
        a.href = lastTranslatedImageUrl;
        a.download = `translated_image_${new Date().getTime()}.jpg`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        alert('Translated IMAGE downloaded!');
    }

    if (downloadOriginal) downloadOriginal.addEventListener('click', downloadOriginalFormat);

    if (clearResults) clearResults.addEventListener('click', () => {
        extractedTextEl.textContent = 'Extracted text will appear here...';
        translatedTextEl.textContent = 'Translated text will appear here...';
        comparisonOriginal.textContent = '';
        comparisonTranslated.textContent = '';
        if (translatedImage) {
            translatedImage.src = '';
            translatedImage.style.display = 'none';
        }
        if (reconstructedPlaceholder) reconstructedPlaceholder.style.display = 'block';
        lastTranslatedImageUrl = null;
        files = [];
        renderPreviews();
    });

    // clear selection (remove previewed files without clearing results)
    clearSelectionBtn.addEventListener('click', () => {
        files = [];
        renderPreviews();
    });

    // progress utility (smooth UI)
    function setProgress(pct) {
        const bar = document.getElementById('progressBar');
        const fill = document.getElementById('progressFill');
        if (!bar || !fill) return;
        if (pct <= 0) { bar.style.display = 'none'; fill.style.width = '0%'; }
        else { bar.style.display = 'block'; fill.style.width = Math.min(100, pct) + '%'; }
    }

    // initial state
    setProgress(0);

})();
