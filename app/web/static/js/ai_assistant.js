// JANASEVA AI - Multilingual Citizen Assistant Client
document.addEventListener("DOMContentLoaded", () => {
    const openBtn = document.getElementById("openAiChat");
    const closeBtn = document.getElementById("closeAiChat");
    const drawer = document.getElementById("aiChatDrawer");
    const input = document.getElementById("aiChatInput");
    const sendBtn = document.getElementById("aiSendBtn");
    const messagesBox = document.getElementById("aiMessages");
    const voiceBtn = document.getElementById("aiVoiceBtn");
    const langBtns = document.querySelectorAll(".lang-btn");
    const promptChips = document.querySelectorAll(".quick-chip");

    let currentLang = "en";

    // Drawer Toggle
    if (openBtn && drawer) {
        openBtn.addEventListener("click", () => {
            drawer.classList.add("open");
            if (input) input.focus();
        });
    }

    if (closeBtn && drawer) {
        closeBtn.addEventListener("click", () => {
            drawer.classList.remove("open");
        });
    }

    // Language Selection
    langBtns.forEach(btn => {
        btn.addEventListener("click", () => {
            langBtns.forEach(b => b.classList.remove("active"));
            btn.classList.add("active");
            currentLang = btn.getAttribute("data-lang");
            
            const greetings = {
                en: "Language set to English. How can I assist you with government schemes today?",
                kn: "ಭಾಷೆಯನ್ನು ಕನ್ನಡಕ್ಕೆ ಹೊಂದಿಸಲಾಗಿದೆ. ಸರ್ಕಾರಿ ಯೋಜನೆಗಳ ಬಗ್ಗೆ ನಿಮ್ಮ ಪ್ರಶ್ನೆ ಕೇಳಿ.",
                hi: "भाषा हिन्दी में सेट की गई है। सरकारी योजनाओं के बारे में अपना प्रश्न पूछें।"
            };
            appendMessage(greetings[currentLang] || greetings.en, "bot");
        });
    });

    // Quick Chips
    promptChips.forEach(chip => {
        chip.addEventListener("click", () => {
            const prompt = chip.getAttribute("data-prompt");
            if (prompt) {
                sendMessage(prompt);
            }
        });
    });

    // Send Message Handler
    async function sendMessage(text) {
        const query = (text || (input ? input.value : "")).trim();
        if (!query) return;

        if (input) input.value = "";
        appendMessage(query, "user");

        // Typing indicator
        const typingId = appendTypingIndicator();

        try {
            const response = await fetch("/api/ai/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: jsonStringify({ message: query, language: currentLang })
            });

            removeTypingIndicator(typingId);

            if (!response.ok) {
                throw new Error("Assistant service temporarily unavailable");
            }

            const data = await response.json();
            appendMessage(data.reply, "bot", data.source);
        } catch (err) {
            removeTypingIndicator(typingId);
            appendMessage("I apologize, but I could not reach the service at this moment. Please try again shortly.", "bot");
        }
    }

    function jsonStringify(obj) {
        return JSON.stringify(obj);
    }

    if (sendBtn) {
        sendBtn.addEventListener("click", () => sendMessage());
    }

    if (input) {
        input.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
                sendMessage();
            }
        });
    }

    // Append Message to UI
    function appendMessage(text, sender, source = null) {
        if (!messagesBox) return;

        const msgDiv = document.createElement("div");
        msgDiv.className = `ai-message ${sender === 'user' ? 'ai-msg-user' : 'ai-msg-bot'}`;

        // Format basic markdown bullets / bold
        let formatted = escapeHtml(text)
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/\n\n/g, '<br><br>')
            .replace(/\n•/g, '<br>&bull;')
            .replace(/\n/g, '<br>');

        let sourceHtml = "";
        if (source) {
            sourceHtml = `<small class="ai-source-tag">Source: ${escapeHtml(source)}</small>`;
        }

        msgDiv.innerHTML = `<p>${formatted}</p>${sourceHtml}`;
        messagesBox.appendChild(msgDiv);
        messagesBox.scrollTop = messagesBox.scrollHeight;
    }

    function appendTypingIndicator() {
        const id = "typing_" + Date.now();
        const typingDiv = document.createElement("div");
        typingDiv.className = "ai-message ai-msg-bot ai-typing";
        typingDiv.id = id;
        typingDiv.innerHTML = "<span>.</span><span>.</span><span>.</span> Janaseva AI is thinking";
        messagesBox.appendChild(typingDiv);
        messagesBox.scrollTop = messagesBox.scrollHeight;
        return id;
    }

    function removeTypingIndicator(id) {
        const el = document.getElementById(id);
        if (el) el.remove();
    }

    function escapeHtml(str) {
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    // Web Speech API Voice Recognition (Kannada, Hindi, English)
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRecognition && voiceBtn) {
        const recognition = new SpeechRecognition();
        recognition.continuous = false;
        recognition.interimResults = false;

        voiceBtn.addEventListener("click", () => {
            const langCodeMap = {
                kn: "kn-IN",
                hi: "hi-IN",
                en: "en-IN"
            };
            recognition.lang = langCodeMap[currentLang] || "en-IN";
            voiceBtn.classList.add("voice-listening");
            voiceBtn.textContent = "🔴";
            try {
                recognition.start();
            } catch (e) {
                voiceBtn.classList.remove("voice-listening");
                voiceBtn.textContent = "🎤";
            }
        });

        recognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript;
            voiceBtn.classList.remove("voice-listening");
            voiceBtn.textContent = "🎤";
            if (transcript) {
                sendMessage(transcript);
            }
        };

        recognition.onerror = () => {
            voiceBtn.classList.remove("voice-listening");
            voiceBtn.textContent = "🎤";
        };

        recognition.onend = () => {
            voiceBtn.classList.remove("voice-listening");
            voiceBtn.textContent = "🎤";
        };
    } else if (voiceBtn) {
        voiceBtn.style.display = "none";
    }
});
