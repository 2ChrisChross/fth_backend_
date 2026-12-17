(() => {
    "use strict";
    const root = document.querySelector("[data-messages-root]");
    if (!root) return;
    const base = `${root.dataset.api}/conversations/`;
    const status = root.querySelector("[data-message-status]");
    const list = root.querySelector("[data-conversations]");
    const thread = root.querySelector("[data-thread]");
    const placeholder = root.querySelector("[data-thread-placeholder]");
    const history = root.querySelector("[data-history]");
    const form = root.querySelector("[data-message-form]");
    const more = root.querySelector("[data-more]");
    const blockButton = root.querySelector("[data-block]");
    let active = null;
    let after = 0;
    let loading = null;
    const text = (tag, content) => { const element = document.createElement(tag); element.textContent = content; return element; };
    const nameFor = (person) => person.name || "Unavailable user";
    const roleFor = (person) => (person.role || "Unavailable").replace(/_/g, " ") + (person.is_mock ? " · Mock" : "");
    const initialsFor = (person) => nameFor(person).trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0] || "").join("").toUpperCase();
    function updateSelection() {
        list.querySelectorAll("[data-conversation-id]").forEach((button) => {
            const selected = Boolean(active && button.dataset.conversationId === String(active.conversation_id));
            button.classList.toggle("is-active", selected);
            button.setAttribute("aria-pressed", String(selected));
        });
    }
    async function api(url, options = {}) {
        const result = await portal.api(url, options);
        if (!result.ok) throw new Error(portal.flatten(result.data) || `Request failed (${result.status}).`);
        return result.data;
    }
    async function loadList() {
        const conversations = await api(base);
        list.replaceChildren();
        let unread = 0;
        conversations.forEach((conversation) => {
            unread += conversation.unread_count;
            const person = conversation.participant;
            const button = document.createElement("button");
            button.type = "button";
            button.className = "message-contact";
            button.dataset.conversationId = conversation.conversation_id;
            const avatar = text("span", initialsFor(person));
            avatar.className = "message-avatar";
            avatar.setAttribute("aria-hidden", "true");
            const info = document.createElement("span");
            info.className = "message-contact-info";
            const name = text("strong", `${nameFor(person)}${person.verified ? " ✓" : ""}`);
            const role = text("span", roleFor(person));
            info.append(name, role);
            button.append(avatar, info);
            if (conversation.unread_count) {
                const unreadBadge = text("span", String(conversation.unread_count));
                unreadBadge.className = "message-unread";
                unreadBadge.setAttribute("aria-label", `${conversation.unread_count} unread`);
                button.append(unreadBadge);
            }
            button.addEventListener("click", () => open(conversation).catch(showError));
            list.append(button);
            if (active && active.conversation_id === conversation.conversation_id) {
                active = conversation;
                updateThread();
            }
        });
        if (!conversations.length) {
            const empty = text("p", "No conversations yet. Start one from a listing or order.");
            empty.className = "message-list-empty";
            list.append(empty);
        }
        updateSelection();
        document.querySelectorAll("[data-unread]").forEach((badge) => { badge.textContent = unread ? (badge.classList.contains("fth-count") ? String(unread) : `(${unread})`) : ""; });
    }
    function showError(error) { status.textContent = error.message || "Could not reach the server."; }
    function updateThread() {
        const person = active.participant;
        root.querySelector("[data-thread-title]").textContent = `${nameFor(person)}${person.verified ? " ✓" : ""}`;
        root.querySelector("[data-thread-detail]").textContent = roleFor(person);
        root.querySelector("[data-thread-avatar]").textContent = initialsFor(person);
        root.querySelector("[data-block-state]").textContent = active.blocked ? "Messaging is unavailable while either participant has blocked the other." : "";
        blockButton.textContent = active.blocked_by_me ? "Unblock" : "Block";
        form.hidden = active.blocked;
    }
    async function open(conversation) {
        active = conversation;
        after = 0;
        loading = null;
        history.replaceChildren();
        placeholder.hidden = true;
        thread.hidden = false;
        updateSelection();
        updateThread();
        await loadMessages();
    }
    async function loadMessages() {
        if (!active || loading) return;
        const ticket = {};
        loading = ticket;
        try {
            const id = active.conversation_id;
            const messages = await api(`${base}${id}/messages/?after=${after}`);
            if (!active || active.conversation_id !== id) return;
            for (const message of messages) {
                const article = document.createElement("article");
                const sender = message.sender_id === active.participant.user_id ? active.participant.name : (message.sender_id ? "You" : "Unavailable user");
                article.className = "message-entry";
                if (message.sender_id && message.sender_id !== active.participant.user_id) article.classList.add("is-mine");
                const bubble = document.createElement("div");
                bubble.className = "message-bubble";
                bubble.append(text("strong", `${sender} · ${new Date(message.created_at).toLocaleString()}`));
                if (message.body) bubble.append(text("p", message.body));
                for (const image of message.images) {
                    const imageData = await api(`${base}${id}/images/${image.image_id}/`);
                    if (!active || active.conversation_id !== id || loading !== ticket) return;
                    const link = document.createElement("a");
                    link.href = imageData.url; link.target = "_blank"; link.rel = "noopener";
                    const picture = document.createElement("img"); picture.src = imageData.url; picture.alt = "Message attachment";
                    link.append(picture); bubble.append(link);
                }
                article.append(bubble);
                history.append(article);
                after = message.message_id;
            }
            more.hidden = messages.length < 100;
            if (messages.length) await api(`${base}${id}/read/`, {method: "POST", body: JSON.stringify({message_id: after})});
            await loadList();
        } finally { if (loading === ticket) loading = null; }
    }
    root.querySelector("[data-refresh]").addEventListener("click", () => {
        (active ? open(active) : loadList()).catch(showError);
    });
    more.addEventListener("click", () => loadMessages().catch(showError));
    blockButton.addEventListener("click", async () => {
        if (!active || !confirm(active.blocked_by_me ? "Unblock this user?" : "Block this user? Neither of you can send messages while blocked.")) return;
        try {
            active = await api(`${base}${active.conversation_id}/block/`, {method: active.blocked_by_me ? "DELETE" : "POST", body: "{}"});
            updateThread(); await loadList();
        } catch (error) { showError(error); }
    });
    root.querySelector("[data-report]").addEventListener("click", async () => {
        if (!active) return;
        const reason = prompt("Why are you reporting this conversation? Staff can review the entire conversation and its images.");
        if (reason === null) return;
        if (!reason.trim()) { status.textContent = "Enter a reason for the report."; return; }
        try {
            await api(`${base}${active.conversation_id}/report/`, {method: "POST", body: JSON.stringify({reason})});
            status.textContent = "Report submitted to staff.";
        } catch (error) { showError(error); }
    });
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!active) return;
        const files = [...form.elements.images.files];
        if (files.length > 5 || files.some((file) => !["image/jpeg", "image/png", "image/webp"].includes(file.type) || file.size > 5 * 1024 * 1024)) {
            status.textContent = "Choose up to five JPG, PNG or WebP images, each no larger than 5 MB.";
            return;
        }
        if (!form.elements.body.value.trim() && !files.length) { status.textContent = "Enter a message or attach an image."; return; }
        const button = form.querySelector("[type=submit]");
        button.disabled = true;
        try {
            const id = active.conversation_id;
            const mockId = active.participant.mock_buyer_id;
            const uploads = [];
            for (const file of files) {
                const slot = await api(`${base}${id}/uploads/`, {method: "POST", body: JSON.stringify({content_type: file.type, size: file.size})});
                const sent = await fetch(slot.upload_url, {method: "PUT", headers: slot.upload_headers, body: file});
                if (!sent.ok) throw new Error("Image upload failed.");
                uploads.push(slot.upload_token);
            }
            const sent = await api(`${base}${id}/messages/`, {method: "POST", body: JSON.stringify({body: form.elements.body.value, uploads})});
            if (mockId) {
                window.dispatchEvent(new CustomEvent("mock-message-sent", {detail: {mockId, conversationId: id, messageId: sent.message_id}}));
            }
            form.reset(); status.textContent = "Message sent."; await open(active);
        } catch (error) {
            status.textContent = `${error.message || "Could not reach the server."} Check the conversation before retrying.`;
        } finally { button.disabled = false; }
    });
    window.messaging = {
        async start(recipientId) {
            const conversation = await api(base, {method: "POST", body: JSON.stringify({recipient_id: recipientId})});
            location.hash = "messages";
            await loadList(); await open(conversation);
        },
        refresh: () => loadList().catch(showError),
        async openConversation(conversation) { await loadList(); await open(conversation); },
        async refreshConversation(id) {
            if (active && active.conversation_id === id) await open(active);
            else await loadList();
        },
        async closeMock(mockId) {
            if (active && active.participant.mock_buyer_id === mockId) {
                active = null;
                loading = null;
                thread.hidden = true;
                placeholder.hidden = false;
                history.replaceChildren();
            }
            await loadList();
        },
    };
    if (portal.hasSession()) loadList().catch(showError);
    setInterval(() => { if (!document.hidden && portal.hasSession()) loadList().catch(showError); }, 30000);
})();
