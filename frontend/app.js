const state = {
    documents: [],
    selectedDocumentIds: new Set(),
    sessionId: null,
};

const uploadForm = document.getElementById("uploadForm");
const pdfFile = document.getElementById("pdfFile");
const uploadStatus = document.getElementById("uploadStatus");
const documentList = document.getElementById("documentList");
const refreshButton = document.getElementById("refreshButton");
const selectionTitle = document.getElementById("selectionTitle");
const chatForm = document.getElementById("chatForm");
const questionInput = document.getElementById("questionInput");
const chatMessages = document.getElementById("chatMessages");
const clearChatButton = document.getElementById("clearChatButton");
const summaryButton = document.getElementById("summaryButton");
const modelSelect = document.getElementById("modelSelect");
const refreshModelsButton = document.getElementById("refreshModelsButton");
const themeToggleButton = document.getElementById("themeToggleButton");
const themeColorMeta = document.getElementById("themeColorMeta");
const languageSelect = document.getElementById("languageSelect");
const voiceButton = document.getElementById("voiceButton");
const voiceStatus = document.getElementById("voiceStatus");
const sendButton = document.getElementById("sendButton");
let isTranscribing = false;
let isReplying = false;

function updateSendButton() {
    sendButton.disabled = isTranscribing || isReplying;
    sendButton.textContent = isTranscribing
        ? "Transcribing..."
        : isReplying
            ? "Replying..."
            : "Send";
}

questionInput.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    if (event.ctrlKey || event.metaKey) {
        event.preventDefault();
        const start = questionInput.selectionStart;
        const end = questionInput.selectionEnd;
        questionInput.setRangeText("\n", start, end, "end");
        return;
    }
    if (!event.shiftKey) {
        event.preventDefault();
        if (questionInput.value.trim() && !sendButton.disabled) {
            chatForm.requestSubmit();
        }
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key.toLowerCase() !== "s" || event.ctrlKey || event.metaKey || event.altKey) {
        return;
    }
    const target = event.target;
    const isTypingField = target instanceof HTMLInputElement
        || target instanceof HTMLTextAreaElement
        || target instanceof HTMLSelectElement
        || target?.isContentEditable;
    if (isTypingField || voiceButton.disabled || event.repeat) return;
    event.preventDefault();
    voiceButton.click();
});

function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    themeToggleButton.textContent = theme === "dark" ? "Light mode" : "Dark mode";
    themeToggleButton.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
    themeColorMeta.setAttribute("content", theme === "dark" ? "#071f23" : "#27aebf");
    localStorage.setItem("pdf-chat-theme", theme);
}

const savedTheme = localStorage.getItem("pdf-chat-theme");
const preferredTheme = window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
applyTheme(savedTheme || preferredTheme);
const evidencePanel = document.getElementById("evidencePanel");
const evidenceContent = document.getElementById("evidenceContent");
const closeEvidenceButton = document.getElementById("closeEvidenceButton");

async function apiRequest(url, options = {}) {
    const response = await fetch(url, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(payload.detail || "Request failed.");
    }
    return payload;
}

function escapeHtml(value) {
    const element = document.createElement("div");
    element.textContent = value;
    return element.innerHTML;
}

function updateSelectionTitle() {
    const selected = state.documents.filter((item) =>
        state.selectedDocumentIds.has(item.document_id)
    );
    selectionTitle.textContent = selected.length
        ? selected.map((item) => item.filename).join(", ")
        : "Select at least one ready document";
}

function renderDocuments() {
    if (!state.documents.length) {
        documentList.innerHTML = '<p class="muted">No documents uploaded yet.</p>';
        updateSelectionTitle();
        return;
    }

    documentList.innerHTML = state.documents
        .map((item) => {
            const checked = state.selectedDocumentIds.has(item.document_id);
            const disabled = item.status !== "ready";
            const chunkText = item.embedding_chunks > 0
                ? `, ${item.embedding_chunks} vector chunks, ${item.embedding_model}`
                : item.status === "embedding"
                    ? `, embedding with ${item.embedding_model}`
                    : "";
            const statusText = `${item.status}, ${item.progress} percent, ${item.total_pages} pages${chunkText}`;
            return `
                <div class="document-card">
                    <input
                        type="checkbox"
                        data-document-select="${item.document_id}"
                        ${checked ? "checked" : ""}
                        ${disabled ? "disabled" : ""}
                    >
                    <div>
                        <strong>${escapeHtml(item.filename)}</strong>
                        <div class="document-meta">${escapeHtml(statusText)}</div>
                        ${item.error_message ? `<div class="document-meta">${escapeHtml(item.error_message)}</div>` : ""}
                    </div>
                    <button class="delete-button" data-document-delete="${item.document_id}" type="button">Delete</button>
                </div>
            `;
        })
        .join("");

    documentList.querySelectorAll("[data-document-select]").forEach((input) => {
        input.addEventListener("change", () => {
            const id = input.dataset.documentSelect;
            if (input.checked) {
                state.selectedDocumentIds.add(id);
            } else {
                state.selectedDocumentIds.delete(id);
            }
            updateSelectionTitle();
        });
    });

    documentList.querySelectorAll("[data-document-delete]").forEach((button) => {
        button.addEventListener("click", async () => {
            const id = button.dataset.documentDelete;
            try {
                await apiRequest(`/api/documents/${id}`, { method: "DELETE" });
                state.selectedDocumentIds.delete(id);
                await loadDocuments();
            } catch (error) {
                window.alert(error.message);
            }
        });
    });

    updateSelectionTitle();
}

async function loadDocuments() {
    const payload = await apiRequest("/api/documents");
    state.documents = payload.documents;
    const validIds = new Set(state.documents.map((item) => item.document_id));
    state.selectedDocumentIds.forEach((id) => {
        if (!validIds.has(id)) {
            state.selectedDocumentIds.delete(id);
        }
    });
    renderDocuments();
}

async function loadModels() {
    refreshModelsButton.disabled = true;
    try {
        const payload = await apiRequest("/api/chat/models");
        if (!payload.models.length) {
            modelSelect.innerHTML = '<option value="">No installed models</option>';
            return;
        }
        modelSelect.innerHTML = payload.models
            .map((model) => `<option value="${escapeHtml(model)}">${escapeHtml(model)}</option>`)
            .join("");
        modelSelect.value = payload.models.includes(payload.default_model)
            ? payload.default_model
            : payload.models[0];
        warmupSelectedModel();
    } catch (error) {
        modelSelect.innerHTML = `<option value="">${escapeHtml(error.message)}</option>`;
    } finally {
        refreshModelsButton.disabled = false;
    }
}

async function warmupSelectedModel() {
    if (!modelSelect.value) return;
    try {
        await apiRequest(
            `/api/chat/models/warmup?model=${encodeURIComponent(modelSelect.value)}`,
            { method: "POST" }
        );
    } catch (error) {
        console.warn("Model warm-up failed:", error.message);
    }
}

function addMessage(role, content, sources = []) {
    const wrapper = document.createElement("div");
    wrapper.className = `message ${role}`;

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    bubble.textContent = content;

    if (sources.length) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "source-button";
        button.textContent = `Show ${sources.length} evidence source${sources.length > 1 ? "s" : ""}`;
        button.addEventListener("click", () => showEvidence(sources));
        bubble.appendChild(document.createElement("br"));
        bubble.appendChild(button);
    }

    wrapper.appendChild(bubble);
    chatMessages.appendChild(wrapper);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function createStreamingMessage() {
    const wrapper = document.createElement("div");
    wrapper.className = "message assistant streaming";
    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    bubble.textContent = "";
    wrapper.appendChild(bubble);
    chatMessages.appendChild(wrapper);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return { wrapper, bubble };
}

function attachSources(bubble, sources) {
    if (!sources.length) {
        return;
    }
    const button = document.createElement("button");
    button.type = "button";
    button.className = "source-button";
    button.textContent = `Show ${sources.length} evidence source${sources.length > 1 ? "s" : ""}`;
    button.addEventListener("click", () => showEvidence(sources));
    bubble.appendChild(document.createElement("br"));
    bubble.appendChild(button);
}

async function streamChat(payload) {
    const response = await fetch("/api/chat/query/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    if (!response.ok) {
        const errorPayload = await response.json().catch(() => ({}));
        throw new Error(errorPayload.detail || "Streaming request failed.");
    }

    const message = createStreamingMessage();
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let sources = [];
    let receivedText = false;
    let finalAnswer = "";

    function processEventLine(line) {
        if (!line.trim()) return;
        const event = JSON.parse(line);
        if (event.type === "meta") {
            state.sessionId = event.session_id;
            sources = event.sources || [];
        } else if (event.type === "token") {
            if (!receivedText) {
                message.bubble.textContent = "";
                receivedText = true;
            }
            message.bubble.appendChild(document.createTextNode(event.content));
            chatMessages.scrollTop = chatMessages.scrollHeight;
        } else if (event.type === "done") {
            finalAnswer = event.answer || finalAnswer;
        } else if (event.type === "error") {
            throw new Error(event.message);
        }
    }

    while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
            processEventLine(line);
        }
        if (done) break;
    }
    if (buffer.trim()) {
        processEventLine(buffer);
    }

    message.wrapper.classList.remove("streaming");
    if (!receivedText) {
        message.bubble.textContent = finalAnswer || "No answer was generated.";
    } else if (finalAnswer && !message.bubble.textContent.trim()) {
        message.bubble.textContent = finalAnswer;
    }
    attachSources(message.bubble, sources);
}

function showEvidence(sources) {
    evidenceContent.innerHTML = sources
        .map((source) => `
            <article class="evidence-card">
                <h4>${escapeHtml(source.filename)}, page ${source.page_number}</h4>
                <p>Retrieval score: ${source.score}</p>
                ${source.excerpt ? `<p>${escapeHtml(source.excerpt)}</p>` : ""}
                <img src="${source.evidence_url}" alt="Evidence page ${source.page_number}">
            </article>
        `)
        .join("");
    evidencePanel.classList.remove("hidden");
}

uploadForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = pdfFile.files[0];
    if (!file) {
        return;
    }

    const formData = new FormData();
    formData.append("file", file);
    uploadStatus.textContent = "Uploading...";

    try {
        const payload = await apiRequest("/api/documents/upload", {
            method: "POST",
            body: formData,
        });
        uploadStatus.textContent = `${payload.filename} is processing.`;
        pdfFile.value = "";
        await loadDocuments();
    } catch (error) {
        uploadStatus.textContent = error.message;
    }
});

chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (isTranscribing) {
        voiceStatus.textContent = "Please wait for the accurate transcript.";
        return;
    }
    const question = questionInput.value.trim();
    const documentIds = [...state.selectedDocumentIds];

    addMessage("user", question);
    questionInput.value = "";
    isReplying = true;
    updateSendButton();

    try {
        await streamChat({
            document_ids: documentIds,
            question,
            session_id: state.sessionId,
            model: modelSelect.value || null,
            language: languageSelect.value,
        });
    } catch (error) {
        addMessage("assistant", error.message);
    } finally {
        isReplying = false;
        updateSendButton();
        questionInput.focus();
    }
});

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let isListening = false;
let voiceBaseText = "";
let mediaRecorder = null;
let microphoneStream = null;
let recordedChunks = [];

function speechLocale() {
    if (languageSelect.value === "bn" || languageSelect.value === "banglish") {
        return "bn-BD";
    }
    return "en-US";
}

function setListening(active, status = "") {
    isListening = active;
    voiceButton.classList.toggle("listening", active);
    voiceButton.setAttribute("aria-pressed", active ? "true" : "false");
    voiceButton.innerHTML = active
        ? '<span aria-hidden="true">■</span> Stop'
        : '<span aria-hidden="true">🎙</span> Speak';
    voiceStatus.textContent = status;
}

async function uploadWhisperRecording(blob) {
    if (!blob.size) return;
    isTranscribing = true;
    updateSendButton();
    voiceStatus.textContent = "Whisper is improving the transcript…";
    const formData = new FormData();
    formData.append("file", blob, "voice.webm");
    const params = new URLSearchParams({ language: languageSelect.value });
    if (modelSelect.value) params.set("model", modelSelect.value);
    try {
        const payload = await apiRequest(`/api/chat/transcribe?${params.toString()}`, {
            method: "POST",
            body: formData,
        });
        questionInput.value = payload.text;
        voiceBaseText = payload.text;
        voiceStatus.textContent = "Preparing the answer model…";
        await warmupSelectedModel();
        voiceStatus.textContent = `Accurate transcript ready (${payload.model})`;
        questionInput.focus();
    } catch (error) {
        voiceStatus.textContent = `${error.message} Browser transcript kept.`;
    } finally {
        isTranscribing = false;
        updateSendButton();
    }
}

function stopMediaRecording() {
    if (mediaRecorder && mediaRecorder.state !== "inactive") {
        mediaRecorder.stop();
    }
    if (microphoneStream) {
        microphoneStream.getTracks().forEach((track) => track.stop());
        microphoneStream = null;
    }
}

if (!window.isSecureContext) {
    voiceButton.disabled = true;
    voiceStatus.textContent = "Voice input needs HTTPS (or localhost on this PC).";
} else if (!SpeechRecognition) {
    voiceButton.disabled = true;
    voiceStatus.textContent = "Voice input requires Chrome or Edge.";
} else {
    recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    recognition.onstart = () => setListening(true, "Listening… speak now");
    recognition.onresult = (event) => {
        let finalText = "";
        let interimText = "";
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
            const transcript = event.results[index][0].transcript;
            if (event.results[index].isFinal) {
                finalText += transcript;
            } else {
                interimText += transcript;
            }
        }
        if (finalText) {
            voiceBaseText = `${voiceBaseText} ${finalText}`.trim();
        }
        questionInput.value = `${voiceBaseText} ${interimText}`.trim();
        voiceStatus.textContent = interimText ? "Transcribing…" : "Listening…";
    };
    recognition.onerror = (event) => {
        const messages = {
            "not-allowed": "Microphone permission was denied.",
            "no-speech": "No speech detected. Try again.",
            network: "Speech service network error.",
        };
        setListening(false, messages[event.error] || `Voice error: ${event.error}`);
        stopMediaRecording();
    };
    recognition.onend = () => {
        if (isListening) {
            setListening(false, questionInput.value ? "Transcript ready" : "Stopped");
        }
    };

    voiceButton.addEventListener("click", async () => {
        if (isListening) {
            recognition.stop();
            stopMediaRecording();
            setListening(false, questionInput.value ? "Transcript ready" : "Stopped");
            return;
        }
        recognition.lang = speechLocale();
        voiceBaseText = questionInput.value.trim();
        try {
            if (window.MediaRecorder && navigator.mediaDevices?.getUserMedia) {
                microphoneStream = await navigator.mediaDevices.getUserMedia({
                    audio: {
                        echoCancellation: true,
                        noiseSuppression: true,
                        autoGainControl: true,
                    },
                });
                recordedChunks = [];
                mediaRecorder = new MediaRecorder(microphoneStream);
                mediaRecorder.ondataavailable = (event) => {
                    if (event.data.size) recordedChunks.push(event.data);
                };
                mediaRecorder.onstop = () => {
                    const blob = new Blob(recordedChunks, {
                        type: mediaRecorder.mimeType || "audio/webm",
                    });
                    if (languageSelect.value === "bn" || languageSelect.value === "banglish") {
                        uploadWhisperRecording(blob);
                    } else {
                        voiceStatus.textContent = questionInput.value
                            ? "Transcript ready"
                            : "No speech detected";
                        questionInput.focus();
                    }
                };
                mediaRecorder.start(250);
            }
            recognition.start();
        } catch (error) {
            stopMediaRecording();
            setListening(false, "Could not start microphone.");
        }
    });
}

clearChatButton.addEventListener("click", async () => {
    if (state.sessionId) {
        try {
            await apiRequest(`/api/chat/sessions/${state.sessionId}`, {
                method: "DELETE",
            });
        } catch (error) {
            console.warn(error);
        }
    }
    state.sessionId = null;
    chatMessages.innerHTML = "";
    addMessage("assistant", "Chat history is clear. Ask a new question when ready.");
});

summaryButton.addEventListener("click", async () => {
    const documentIds = [...state.selectedDocumentIds];
    if (documentIds.length !== 1) {
        window.alert("Select exactly one ready PDF to generate its README summary.");
        return;
    }

    summaryButton.disabled = true;
    summaryButton.textContent = "Summarizing...";
    addMessage("assistant", "I am summarizing the full PDF. This may take a few minutes.");
    try {
        const modelQuery = modelSelect.value
            ? `?model=${encodeURIComponent(modelSelect.value)}`
            : "";
        const payload = await apiRequest(
            `/api/documents/${documentIds[0]}/summary-readme${modelQuery}`,
            { method: "POST" }
        );
        addMessage("assistant", `README summary created for ${payload.filename}.`);
        window.open(payload.readme_url, "_blank");
    } catch (error) {
        addMessage("assistant", error.message);
    } finally {
        summaryButton.disabled = false;
        summaryButton.textContent = "Generate README";
    }
});

closeEvidenceButton.addEventListener("click", () => {
    evidencePanel.classList.add("hidden");
});

refreshButton.addEventListener("click", loadDocuments);
refreshModelsButton.addEventListener("click", loadModels);
modelSelect.addEventListener("change", warmupSelectedModel);
themeToggleButton.addEventListener("click", () => {
    applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
});

loadDocuments().catch((error) => {
    documentList.innerHTML = `<p class="muted">${escapeHtml(error.message)}</p>`;
});
loadModels();

setInterval(() => {
    const hasProcessingDocument = state.documents.some((item) =>
        !["ready", "failed"].includes(item.status)
    );
    if (hasProcessingDocument) {
        loadDocuments().catch(console.error);
    }
}, 2500);
