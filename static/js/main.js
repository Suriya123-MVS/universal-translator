// --------------------- Navigation ---------------------
function navigateToFeature(route) {
    window.location.href = route;
}
window.navigateToFeature = navigateToFeature;

// --------------------- Smooth Scroll ---------------------
document.addEventListener("DOMContentLoaded", () => {
    const navLinks = document.querySelectorAll('a[href^="#"]');

    navLinks.forEach(link => {
        link.addEventListener("click", e => {
            e.preventDefault();
            const target = document.querySelector(link.getAttribute("href"));
            if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
        });
    });

    // Navbar scroll effect
    window.addEventListener("scroll", () => {
        const navbar = document.querySelector(".navbar");
        if (window.scrollY > 100) {
            navbar.style.background = "rgba(255, 255, 255, 0.98)";
            navbar.style.boxShadow = "0 2px 20px rgba(0,0,0,0.15)";
        } else {
            navbar.style.background = "rgba(255, 255, 255, 0.95)";
            navbar.style.boxShadow = "0 2px 20px rgba(0,0,0,0.1)";
        }
    });

    // Feature card animations
    const cards = document.querySelectorAll(".feature-card");
    cards.forEach(card => {
        card.addEventListener("mouseenter", () => {
            card.style.transform = "translateY(-10px)";
            card.style.transition = "transform 0.3s ease";
        });
        card.addEventListener("mouseleave", () => {
            card.style.transform = "translateY(0)";
        });
    });

    // Button click effects
    document.querySelectorAll(".btn").forEach(btn => {
        btn.addEventListener("click", () => {
            btn.style.transform = "scale(0.95)";
            setTimeout(() => btn.style.transform = "scale(1)", 150);
        });
    });
});

// --------------------- API Wrapper ---------------------
const API = {
    async startRecording() {
        try {
            const response = await fetch("/api/start-recording/", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ source_language: "en", target_language: "es" })
            });

            if (!response.ok) return { status: "error", message: await response.text() };
            return await response.json();

        } catch (err) {
            return { status: "error", message: err.message };
        }
    },

    async stopRecording(transcript, sourceLang = "en", targetLang = "es") {
        try {
            const response = await fetch("/api/stop-recording/", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    source_language: sourceLang,
                    target_language: targetLang,
                    transcript: transcript || "Hello, this is a test"
                })
            });

            if (!response.ok) return { status: "error", message: await response.text() };
            return await response.json();

        } catch (err) {
            return { status: "error", message: err.message };
        }
    },

    async convertTextToSign(text) {
        try {
            const response = await fetch("/api/text-to-sign/", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text })
            });

            if (!response.ok) return { status: "error", message: await response.text() };
            return await response.json();

        } catch (err) {
            return { status: "error", message: err.message };
        }
    },

    async processSign() {
        try {
            const response = await fetch("/api/process-sign/", { method: "POST" });
            if (!response.ok) return { status: "error", message: await response.text() };
            return await response.json();

        } catch (err) {
            return { status: "error", message: err.message };
        }
    },

    async uploadDocument(file, targetLanguage = "es", sourceLanguage = "auto") {
        try {
            const formData = new FormData();
            formData.append("file", file);
            formData.append("target_language", targetLanguage);
            formData.append("source_language", sourceLanguage);

            const response = await fetch("/api/upload-document/", {
                method: "POST",
                body: formData
            });

            if (!response.ok) return { status: "error", message: await response.text() };
            return await response.json();

        } catch (err) {
            return { status: "error", message: err.message };
        }
    },

    async uploadImage(file, targetLanguage = "en", sourceLanguage = "auto", ocrLanguage = "auto") {
        try {
            const formData = new FormData();
            formData.append("file", file);
            formData.append("target_language", targetLanguage);
            formData.append("source_language", sourceLanguage);
            formData.append("ocr_language", ocrLanguage);

            const response = await fetch("/api/upload-image/", {
                method: "POST",
                body: formData
            });

            if (!response.ok) return { status: "error", message: await response.text() };
            return await response.json();

        } catch (err) {
            return { status: "error", message: err.message };
        }
    },

    async uploadVideo(file, targetLanguage = "es") {
        try {
            const formData = new FormData();
            formData.append("file", file);
            formData.append("target_language", targetLanguage);

            const response = await fetch("/api/upload-video/", {
                method: "POST",
                body: formData
            });

            if (!response.ok) return { status: "error", message: await response.text() };
            return await response.json();

        } catch (err) {
            return { status: "error", message: err.message };
        }
    }
};

window.API = API;
