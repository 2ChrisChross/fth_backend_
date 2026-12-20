// Shared Messages (UI refresh ticket 07), used by the Farmer, Buyer and Mover
// portals. Needs window.portal (the page's portal.js), window.fthFormat and
// window.fthLook (the shared look). The list polls every 30 seconds.
//
// A sender can unsend their own message for MESSAGE_UNSEND_MINUTES (the
// server's unsend_until); both people then see "Message unsent" (capstone
// ticket 36).
//
//   window.messaging.start(recipientId, about?)  open (or create) the
//       conversation with a user; `about` = {order_id, crop_name} when started
//       from an Order: the row and the thread name that Order, and the draft
//       starts with "Order #12 (Tomato): " so the other side sees it too.
//
// On a phone the list and a conversation are two screens: the root's
// data-view is "list" or "thread", and the thread has a back button.
(() => {
    "use strict";
    const root = document.querySelector("[data-messages-root]");
    if (!root) return;
    const format = window.fthFormat;
    const look = window.fthLook;
    const base = `${root.dataset.api}/conversations/`;
    const status = root.querySelector("[data-message-status]");
    const list = root.querySelector("[data-conversations]");
    const thread = root.querySelector("[data-thread]");
    const placeholder = root.querySelector("[data-thread-placeholder]");
    const history = root.querySelector("[data-history]");
    const form = root.querySelector("[data-message-form]");
    const more = root.querySelector("[data-more]");
    const blockButton = root.querySelector("[data-block]");
    const reportDialog = root.querySelector("[data-report-dialog]");
    const reportForm = root.querySelector("[data-report-form]");
    // The Order each conversation was last opened from, on this page.
    const about = new Map();
    let active = null;
    let after = 0;
    let loading = null;

    const ROLES = {Farmer: "Farmer", Bulk_Buyer: "Buyer", Mover_Manager: "Mover"};
    const node = (tag, className, content) => {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (content !== undefined) element.textContent = content;
        return element;
    };
    const nameFor = (person) => person.name || "Unavailable user";
    const roleFor = (person) => (person.is_mock ? "Test buyer" : ROLES[person.role] || "Unavailable");
    const initialsFor = (person) => nameFor(person).trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0] || "").join("").toUpperCase();
    const photos = (count) => (count === 1 ? "1 photo" : `${count} photos`);
    const UNSENT = "Message unsent";
    function preview(last) {
        if (!last) return "No messages yet";
        const body = last.unsent ? UNSENT : (last.body || "").trim() || (last.image_count ? photos(last.image_count) : "");
        return `${last.from_me ? "You: " : ""}${body}`;
    }
    // Today's messages show their time; older ones their day.
    function when(value) {
        if (!value) return "";
        const day = format.date(value);
        return day === "Today" ? format.time(value) : day;
    }
    // The Order a conversation is about: the one it was opened from here, or
    // the last "Order #N" in its latest message.
    function orderFor(conversation) {
        const known = about.get(conversation.conversation_id);
        if (known) return known.order_id;
        const mentions = [...((conversation.last_message && conversation.last_message.body) || "").matchAll(/\bOrder #(\d+)/gi)];
        return mentions.length ? Number(mentions[mentions.length - 1][1]) : null;
    }
    const lastAt = (conversation) => (conversation.last_message ? Date.parse(conversation.last_message.created_at) : -Infinity);

    async function api(url, options = {}) {
        const result = await portal.api(url, options);
        if (!result.ok) throw new Error(portal.flatten(result.data) || `Request failed (${result.status}).`);
        return result.data;
    }
    function say(message) { status.textContent = message; status.hidden = !message; }
    function showError(error) { say(error.message || "Could not reach the server."); }

    function row(conversation) {
        const person = conversation.participant;
        const button = node("button", "fth-msg-row");
        button.type = "button";
        button.dataset.conversationId = conversation.conversation_id;
        if (conversation.unread_count) button.classList.add("is-unread");
        const avatar = node("span", "fth-msg-avatar", initialsFor(person));
        avatar.setAttribute("aria-hidden", "true");
        const main = node("span", "fth-msg-row-main");
        const top = node("span", "fth-msg-row-top");
        top.append(node("strong", "fth-msg-name", nameFor(person)));
        const time = conversation.last_message ? when(conversation.last_message.created_at) : "";
        if (time) top.append(node("span", "fth-msg-time", time));
        const sub = node("span", "fth-msg-row-sub");
        sub.append(node("span", "", roleFor(person)));
        const order = orderFor(conversation);
        if (order) sub.append(node("span", "fth-msg-order", `Order #${order}`));
        main.append(top, sub, node("span", "fth-msg-preview", preview(conversation.last_message)));
        button.append(avatar, main);
        if (conversation.unread_count) {
            const count = node("span", "fth-count", String(conversation.unread_count));
            count.setAttribute("aria-label", `${conversation.unread_count} unread`);
            button.append(count);
        }
        button.addEventListener("click", () => open(conversation).catch(showError));
        return button;
    }

    function updateSelection() {
        list.querySelectorAll("[data-conversation-id]").forEach((button) => {
            const selected = Boolean(active && button.dataset.conversationId === String(active.conversation_id));
            button.classList.toggle("is-active", selected);
            if (selected) button.setAttribute("aria-current", "true");
            else button.removeAttribute("aria-current");
        });
    }

    async function loadList() {
        const conversations = await api(base);
        const sorted = [...conversations].sort((a, b) => lastAt(b) - lastAt(a));
        list.replaceChildren();
        let unread = 0;
        sorted.forEach((conversation) => {
            unread += conversation.unread_count;
            list.append(row(conversation));
            if (active && active.conversation_id === conversation.conversation_id) {
                active = conversation;
                updateThread();
            }
        });
        if (!sorted.length) list.append(node("p", "fth-msg-list-empty", "No conversations yet. Use Message on an Order to start one."));
        updateSelection();
        document.querySelectorAll("[data-unread]").forEach((badge) => { badge.textContent = unread ? (badge.classList.contains("fth-count") ? String(unread) : `(${unread})`) : ""; });
    }

    function updateThread() {
        const person = active.participant;
        root.querySelector("[data-thread-title]").textContent = nameFor(person);
        const order = orderFor(active);
        root.querySelector("[data-thread-detail]").textContent = order ? `${roleFor(person)} · Order #${order}` : roleFor(person);
        root.querySelector("[data-thread-avatar]").textContent = initialsFor(person);
        const blockState = root.querySelector("[data-block-state]");
        blockState.textContent = active.blocked ? "You can't send messages while either of you has blocked the other." : "";
        blockState.hidden = !active.blocked;
        root.querySelector("[data-block-label]").textContent = active.blocked_by_me ? "Unblock" : "Block";
        form.hidden = active.blocked;
    }

    const phone = () => Boolean(window.matchMedia && window.matchMedia("(max-width: 759px)").matches);
    // The list, or one conversation: on a phone they are two screens.
    function show(view) {
        root.dataset.view = view;
        if (phone() && window.scrollTo) window.scrollTo(0, 0);
    }
    async function open(conversation) {
        active = conversation;
        after = 0;
        loading = null;
        history.replaceChildren();
        placeholder.hidden = true;
        thread.hidden = false;
        show("thread");
        updateSelection();
        updateThread();
        await loadMessages();
    }
    function close() {
        const id = active && active.conversation_id;
        active = null;
        loading = null;
        thread.hidden = true;
        placeholder.hidden = false;
        history.replaceChildren();
        show("list");
        updateSelection();
        const opened = id && list.querySelector(`[data-conversation-id="${id}"]`);
        if (opened && opened.focus) opened.focus();
    }

    function entry(message) {
        const mine = Boolean(message.sender_id && message.sender_id !== active.participant.user_id);
        const sender = message.sender_id === active.participant.user_id ? nameFor(active.participant) : (message.sender_id ? "You" : "Unavailable user");
        const article = node("div", mine ? "fth-msg-entry is-mine" : "fth-msg-entry");
        const bubble = node("div", "fth-msg-bubble");
        bubble.append(node("span", "fth-msg-meta", `${sender} · ${format.dateTime(message.created_at)}`));
        if (message.unsent) bubble.append(node("p", "fth-msg-unsent", UNSENT));
        else if (message.body) bubble.append(node("p", "", message.body));
        if (mine && !message.unsent && message.unsend_until && Date.parse(message.unsend_until) > Date.now()) {
            const button = node("button", "fth-msg-unsend", "Unsend");
            button.type = "button";
            button.addEventListener("click", () => unsend(message).catch(showError));
            bubble.append(button);
        }
        article.append(bubble);
        return {article, bubble, images: message.unsent ? [] : message.images || []};
    }

    async function unsend(message) {
        if (!active) return;
        const yes = await look.confirm({
            title: "Unsend this message?",
            message: "Both of you will see \"Message unsent\" instead. Staff can still read it if the conversation is reported.",
            confirmLabel: "Unsend", cancelLabel: "Keep", tone: "danger",
        });
        if (!yes || !active) return;
        await api(`${base}${active.conversation_id}/messages/${message.message_id}/`, {method: "DELETE"});
        await open(active);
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
                const {article, bubble, images} = entry(message);
                for (const image of images) {
                    const imageData = await api(`${base}${id}/images/${image.image_id}/`);
                    if (!active || active.conversation_id !== id || loading !== ticket) return;
                    const link = node("a", "fth-msg-photo");
                    link.href = imageData.url; link.target = "_blank"; link.rel = "noopener";
                    const picture = node("img"); picture.src = imageData.url; picture.alt = "Photo in message";
                    link.append(picture); bubble.append(link);
                }
                history.append(article);
                after = message.message_id;
            }
            history.scrollTop = history.scrollHeight;
            more.hidden = messages.length < 100;
            if (messages.length) await api(`${base}${id}/read/`, {method: "POST", body: JSON.stringify({message_id: after})});
            await loadList();
        } finally { if (loading === ticket) loading = null; }
    }

    root.querySelector("[data-back]").addEventListener("click", close);
    more.addEventListener("click", () => loadMessages().catch(showError));
    blockButton.addEventListener("click", async () => {
        if (!active) return;
        if (!active.blocked_by_me) {
            const yes = await look.confirm({
                title: `Block ${nameFor(active.participant)}?`,
                message: "Neither of you can send messages while one of you has blocked the other. You can unblock later.",
                confirmLabel: "Block", cancelLabel: "Cancel", tone: "danger",
            });
            if (!yes || !active) return;
        }
        try {
            active = await api(`${base}${active.conversation_id}/block/`, {method: active.blocked_by_me ? "DELETE" : "POST", body: "{}"});
            updateThread(); await loadList();
        } catch (error) { showError(error); }
    });
    root.querySelector("[data-report]").addEventListener("click", () => {
        if (!active) return;
        reportForm.reset();
        reportDialog.showModal();
    });
    root.querySelector("[data-report-cancel]").addEventListener("click", () => reportDialog.close());
    reportForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const reason = reportForm.elements.reason.value.trim();
        const error = reportForm.querySelector("[data-report-error]");
        if (!reason) { error.textContent = "Say what is wrong."; return; }
        error.textContent = "";
        try {
            await api(`${base}${active.conversation_id}/report/`, {method: "POST", body: JSON.stringify({reason})});
            reportDialog.close();
            say("Report sent to Staff.");
        } catch (failure) { error.textContent = failure.message || "Could not reach the server."; }
    });
    form.elements.images.addEventListener("change", () => {
        const count = form.elements.images.files.length;
        root.querySelector("[data-attach-label]").textContent = count ? photos(count) : "Add photos";
    });
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (!active) return;
        const files = [...form.elements.images.files];
        if (files.length > 5 || files.some((file) => !["image/jpeg", "image/png", "image/webp"].includes(file.type) || file.size > 5 * 1024 * 1024)) {
            say("Choose up to 5 photos (JPG, PNG or WebP), each no larger than 5 MB.");
            return;
        }
        if (!form.elements.body.value.trim() && !files.length) { say("Write a message or add a photo."); return; }
        const button = form.querySelector("[type=submit]");
        button.disabled = true;
        try {
            const id = active.conversation_id;
            const mockId = active.participant.mock_buyer_id;
            const uploads = [];
            for (const file of files) {
                const slot = await api(`${base}${id}/uploads/`, {method: "POST", body: JSON.stringify({content_type: file.type, size: file.size})});
                const sent = await fetch(slot.upload_url, {method: "PUT", headers: slot.upload_headers, body: file});
                if (!sent.ok) throw new Error("Photo upload failed.");
                uploads.push(slot.upload_token);
            }
            const sent = await api(`${base}${id}/messages/`, {method: "POST", body: JSON.stringify({body: form.elements.body.value, uploads})});
            if (mockId) {
                window.dispatchEvent(new CustomEvent("mock-message-sent", {detail: {mockId, conversationId: id, messageId: sent.message_id}}));
            }
            form.reset(); root.querySelector("[data-attach-label]").textContent = "Add photos"; say("");
            await open(active);
        } catch (error) {
            say(`${error.message || "Could not reach the server."} Check the conversation before sending again.`);
        } finally { button.disabled = false; }
    });

    window.messaging = {
        async start(recipientId, order) {
            const conversation = await api(base, {method: "POST", body: JSON.stringify({recipient_id: recipientId})});
            if (order && order.order_id) about.set(conversation.conversation_id, order);
            location.hash = "messages";
            await loadList(); await open(conversation);
            const draft = form.elements.body;
            if (order && order.order_id && !draft.value.trim()) {
                draft.value = `Order #${order.order_id}${order.crop_name ? ` (${order.crop_name})` : ""}: `;
            }
            if (draft.focus) draft.focus();
        },
        refresh: () => loadList().catch(showError),
        async openConversation(conversation) { await loadList(); await open(conversation); },
        async refreshConversation(id) {
            if (active && active.conversation_id === id) await open(active);
            else await loadList();
        },
        async closeMock(mockId) {
            if (active && active.participant.mock_buyer_id === mockId) close();
            await loadList();
        },
    };
    say("");
    if (portal.hasSession()) loadList().catch(showError);
    setInterval(() => { if (!document.hidden && portal.hasSession()) loadList().catch(showError); }, 30000);
})();
