// Right Desk sidebar. Mounts only when frappe.boot.desk_assistant.enabled.

frappe.provide("desk_assistant");

desk_assistant.MIN_WIDTH = 320;
desk_assistant.DEFAULT_WIDTH = 360;
desk_assistant.LAYOUT = 2;
desk_assistant._save_timer = null;
desk_assistant._last_prefs = null;
desk_assistant.SKIP_CONTEXT = [
	"User AI Settings",
	"AI Assistant Settings",
	"AI Chat Session",
	"AI Chat Message",
	"AI Assistant Audit Log",
];
desk_assistant.session = null;
desk_assistant.session_title = "";
desk_assistant.PROVIDERS = [
	"openai",
	"anthropic",
	"google",
	"groq",
	"openrouter",
	"ollama",
	"openai_compatible",
];

desk_assistant.ICONS = {
	copy: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
	check: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>',
	retry: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>',
	edit: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 3a2.83 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/><path d="m15 5 4 4"/></svg>',
	sparkles: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"/><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z"/></svg>',
	shield: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>',
	chart: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><rect x="7" y="10" width="3" height="7" rx="1"/><rect x="13" y="6" width="3" height="11" rx="1"/></svg>',
	layers: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 12 12 17 22 12"/><polyline points="2 17 12 22 22 17"/></svg>',
	settings: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
	help: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
	wide: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="7 8 3 12 7 16"/><polyline points="17 8 21 12 17 16"/><line x1="3" y1="12" x2="21" y2="12"/></svg>',
	collapse: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="9 18 15 12 9 6"/></svg>',
	plus: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>',
	image: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/></svg>',
	send: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>',
	stop: '<svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="5" y="5" width="14" height="14" rx="2.5"/></svg>',
	chevron: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="9 18 15 12 9 6"/></svg>',
	close: '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
	alert: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>',
	history: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/></svg>',
	trash: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>',
	arrow_down: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="12" y1="5" x2="12" y2="19"/><polyline points="19 12 12 19 5 12"/></svg>',
};

desk_assistant._pending_images = [];
desk_assistant.MAX_IMAGES = 4;
desk_assistant.MAX_IMAGE_DIM = 1600;

desk_assistant.boot = function () {
	return frappe.boot.desk_assistant || { enabled: false };
};

desk_assistant.start = function () {
	desk_assistant.bind_realtime();
	if (desk_assistant._started && document.getElementById("desk-assistant-panel")) {
		return;
	}
	if (desk_assistant.boot().enabled) {
		desk_assistant._started = true;
		desk_assistant.mount();
		return;
	}
	if (desk_assistant._status_checked) {
		return;
	}
	desk_assistant._status_checked = true;
	if (!frappe.call) {
		return;
	}
	// Bootinfo is cached per user; Settings.enabled can change without a new boot.
	frappe.call({
		method: "desk_assistant.api.chat.get_status",
		callback: function (r) {
			if (!(r.message && r.message.enabled)) {
				return;
			}
			frappe.boot.desk_assistant = Object.assign({}, desk_assistant.boot(), r.message);
			desk_assistant._started = true;
			desk_assistant.mount();
		},
	});
};

desk_assistant.bind_realtime = function () {
	if (desk_assistant._realtime_bound) {
		return;
	}
	if (!(window.frappe && frappe.realtime && frappe.realtime.on)) {
		return;
	}
	desk_assistant._realtime_bound = true;
	frappe.realtime.on("desk_assistant_status_changed", function (data) {
		try {
			const open_on_enable = !!(data && data.enabled);
			desk_assistant.sync_live_status(open_on_enable);
		} catch (e) {
			console.error(e);
		}
	});
};

desk_assistant.unmount = function () {
	desk_assistant.stop();
	if (desk_assistant._resize_observer) {
		try {
			desk_assistant._resize_observer.disconnect();
		} catch (e) {
			// ignore
		}
		desk_assistant._resize_observer = null;
	}
	$("#desk-assistant-panel, #desk-assistant-tab").remove();
	$("body").removeClass(
		"desk-assistant-docked desk-assistant-open desk-assistant-collapsed desk-assistant-resizing"
	);
	desk_assistant._started = false;
};

desk_assistant.reload_open_settings_form = function () {
	if (
		window.cur_frm &&
		cur_frm.doctype === "User AI Settings" &&
		cur_frm.doc &&
		cur_frm.doc.user === frappe.session.user &&
		!cur_frm.is_dirty() &&
		typeof cur_frm.reload_doc === "function"
	) {
		cur_frm.reload_doc();
	}
};

desk_assistant.sync_live_status = function (open_on_enable, on_done) {
	if (!frappe.call) {
		return;
	}
	frappe.call({
		method: "desk_assistant.api.chat.get_status",
		callback: function (r) {
			const msg = r.message || { enabled: false };
			const was_mounted = !!document.getElementById("desk-assistant-panel");
			if (!msg.enabled) {
				frappe.boot.desk_assistant = Object.assign({}, desk_assistant.boot(), {
					enabled: false,
				});
				if (was_mounted) {
					desk_assistant.unmount();
				}
				if (typeof on_done === "function") {
					on_done(msg);
				}
				return;
			}
			desk_assistant.apply_status(msg);
			if (!was_mounted) {
				desk_assistant._started = true;
				desk_assistant.mount();
				if (open_on_enable) {
					desk_assistant.apply_layout(
						desk_assistant.clamp_width(desk_assistant.current_width()),
						false
					);
				}
				if (typeof on_done === "function") {
					on_done(msg);
				}
				return;
			}
			const $empty = $("#desk-assistant-messages .desk-assistant-empty");
			if ($empty.length) {
				$empty.replaceWith(desk_assistant.empty_state_html());
			}
			if ($("#desk-assistant-panel").hasClass("is-settings")) {
				desk_assistant.fill_panel_settings();
			}
			if (typeof on_done === "function") {
				on_done(msg);
			}
		},
	});
};

desk_assistant.open = function () {
	if (!desk_assistant.boot().enabled) {
		frappe.show_alert({
			message: __(
				"Desk Assistant is not enabled for this user. Ask an admin to assign the AI Assistant User role."
			),
			indicator: "orange",
		});
		return;
	}
	if (!desk_assistant._started) {
		desk_assistant._started = true;
		desk_assistant.mount();
	} else if (!document.getElementById("desk-assistant-panel")) {
		desk_assistant.mount();
	}
	desk_assistant.apply_layout(desk_assistant.clamp_width(desk_assistant.current_width()), false);
	setTimeout(function () {
		$("#desk-assistant-input").trigger("focus");
	}, 50);
};

desk_assistant.register_search = function () {
	if (desk_assistant._search_registered) {
		return;
	}
	if (!(frappe.search && frappe.search.utils && frappe.search.utils.make_function_searchable)) {
		return;
	}
	if (!desk_assistant.boot().enabled) {
		return;
	}
	desk_assistant._search_registered = true;
	frappe.search.utils.make_function_searchable(desk_assistant.open, __("Open Desk Assistant"));
	frappe.search.utils.make_function_searchable(desk_assistant.open, __("Desk Assistant"));
};

desk_assistant.mount = function () {
	if (!(desk_assistant.boot().enabled)) {
		return;
	}
	desk_assistant.register_search();
	if (document.getElementById("desk-assistant-panel")) {
		return;
	}

	const boot = desk_assistant.boot();
	const stored = desk_assistant.read_local();
	const width = stored.width || boot.sidebar_width || desk_assistant.DEFAULT_WIDTH;
	// LAYOUT 2 docks in the body flex row. Ignore older overlay collapse prefs.
	let collapsed = !!boot.sidebar_collapsed;
	if (stored.layout === desk_assistant.LAYOUT && stored.collapsed != null) {
		collapsed = stored.collapsed;
	}

	desk_assistant.inject(width, collapsed);
	desk_assistant.bind();
	desk_assistant.apply_layout(width, collapsed);
	desk_assistant.update_context();
	desk_assistant.refresh_status();
	desk_assistant.restore_session();
	desk_assistant.maybe_show_tutorial();
};

desk_assistant.read_local = function () {
	try {
		return JSON.parse(localStorage.getItem("desk_assistant_sidebar") || "{}");
	} catch (e) {
		return {};
	}
};

desk_assistant.write_local = function (width, collapsed) {
	try {
		localStorage.setItem(
			"desk_assistant_sidebar",
			JSON.stringify({
				layout: desk_assistant.LAYOUT,
				width: width,
				collapsed: collapsed,
			})
		);
	} catch (e) {
		// ignore storage quota or privacy-mode errors
	}
};

desk_assistant.meta_label = function () {
	const boot = desk_assistant.boot();
	return [boot.provider, boot.model].filter(Boolean).join(" · ") || __("No model set");
};

desk_assistant.empty_copy = function () {
	if (desk_assistant.boot().has_api_key) {
		return __(
			"Ask about invoices, stock, customers, or the open document. Answers use only data you can already read."
		);
	}
	return __("Add your API key with the gear, or ask an admin to set a site default.");
};

desk_assistant.STARTER_PROMPTS = [
	__("My open ToDos"),
	__("Top 5 sales invoices this year"),
	__("Monthly sales bar chart"),
];

desk_assistant.empty_state_html = function () {
	const has_key = !!desk_assistant.boot().has_api_key;
	const copy = desk_assistant.escape_html(desk_assistant.empty_copy());
	if (!has_key) {
		return (
			'<div class="desk-assistant-empty">' +
			'<div class="da-empty-icon" aria-hidden="true">' +
			desk_assistant.ICONS.sparkles +
			"</div>" +
			'<div class="da-empty-text">' +
			copy +
			"</div>" +
			'<button type="button" class="btn btn-primary btn-xs da-empty-setup">' +
			desk_assistant.escape_html(__("Configure AI settings")) +
			"</button>" +
			"</div>"
		);
	}
	const chips = (desk_assistant.STARTER_PROMPTS || [])
		.map(function (prompt) {
			const esc = desk_assistant.escape_html(prompt);
			return '<button type="button" class="da-starter-chip" data-prompt="' + esc + '">' + esc + "</button>";
		})
		.join("");
	return (
		'<div class="desk-assistant-empty">' +
		'<div class="da-empty-icon" aria-hidden="true">' +
		desk_assistant.ICONS.sparkles +
		"</div>" +
		'<div class="da-empty-text">' +
		copy +
		"</div>" +
		'<div class="da-starter-chips">' +
		chips +
		"</div>" +
		"</div>"
	);
};

desk_assistant.refresh_header = function () {
	const meta = desk_assistant.meta_label();
	$(".desk-assistant-meta").attr("title", meta).text(meta);
};

desk_assistant.apply_status = function (msg) {
	if (!msg) {
		return;
	}
	const next = {};
	if (msg.provider != null) {
		next.provider = msg.provider;
	}
	if (msg.model != null) {
		next.model = msg.model;
	}
	if (msg.has_api_key != null) {
		next.has_api_key = !!msg.has_api_key;
	}
	if (msg.enabled != null) {
		next.enabled = msg.enabled;
	}
	frappe.boot.desk_assistant = Object.assign({}, desk_assistant.boot(), next);
	desk_assistant.refresh_header();
};

desk_assistant.refresh_status = function () {
	frappe.call({
		method: "desk_assistant.api.chat.get_status",
		callback: function (r) {
			if (!(r.message && r.message.enabled)) {
				return;
			}
			desk_assistant.apply_status(r.message);
			const $empty = $("#desk-assistant-messages .desk-assistant-empty");
			if ($empty.length) {
				$empty.replaceWith(desk_assistant.empty_state_html());
			}
		},
	});
};

desk_assistant.inject = function (width, collapsed) {
	const meta = desk_assistant.meta_label();
	const html = `
		<div id="desk-assistant-panel" class="desk-assistant-panel" aria-label="${__("Desk Assistant")}">
			<div class="desk-assistant-handle" title="${__("Resize")}"></div>
			<div class="desk-assistant-header">
				<div class="desk-assistant-brand">
					<span class="desk-assistant-brand-ico" aria-hidden="true">${desk_assistant.ICONS.sparkles}</span>
					<div class="desk-assistant-title">${__("Assistant")}</div>
				</div>
				<div class="desk-assistant-meta" title="${frappe.utils.escape_html(meta)}">${frappe.utils.escape_html(meta)}</div>
				<div class="desk-assistant-header-actions">
					<button type="button" class="da-icon-btn da-clear" title="${__("New chat")}" aria-label="${__("New chat")}">${desk_assistant.ICONS.plus}</button>
					<button type="button" class="da-icon-btn da-history" title="${__("Chat history")}" aria-label="${__("Chat history")}" aria-pressed="false">${desk_assistant.ICONS.history}</button>
					<button type="button" class="da-icon-btn da-wide" title="${__("Wide")}" aria-label="${__("Wide")}" aria-pressed="false">${desk_assistant.ICONS.wide}</button>
					<button type="button" class="da-icon-btn da-help" title="${__("Quick Guide")}" aria-label="${__("Quick Guide")}">${desk_assistant.ICONS.help}</button>
					<button type="button" class="da-icon-btn da-settings" title="${__("Your AI settings")}" aria-label="${__("Your AI settings")}">${desk_assistant.ICONS.settings}</button>
					<button type="button" class="da-icon-btn da-collapse" title="${__("Collapse")}" aria-label="${__("Collapse")}">${desk_assistant.ICONS.collapse}</button>
				</div>
			</div>
			<div class="desk-assistant-context" id="desk-assistant-context"></div>
			<div class="desk-assistant-history" id="desk-assistant-history" hidden>
				<div class="da-history-head">
					<span class="da-history-heading">${__("Recent chats")}</span>
					<button type="button" class="btn btn-default btn-xs da-history-new">${__("New chat")}</button>
				</div>
				<div class="da-history-list" id="da-history-list"></div>
			</div>
			<div class="desk-assistant-settings" id="desk-assistant-settings" hidden>
				<label class="da-set-label">${__("Saved providers")}
					<span class="da-set-profile-row">
						<select id="da-set-profile"></select>
						<button type="button" class="btn btn-default btn-xs da-add-profile" title="${__("Add another provider or model")}">+</button>
						<button type="button" class="btn btn-default btn-xs da-del-profile" title="${__("Delete this saved provider")}">−</button>
					</span>
				</label>
				<label class="da-set-label">${__("Provider")}
					<select id="da-set-provider"></select>
				</label>
				<label class="da-set-label">${__("API Key")}
					<input id="da-set-key" type="password" autocomplete="off" />
				</label>
				<div class="da-set-fetch">
					<button type="button" class="btn btn-default btn-sm da-fetch-models">${__("Fetch models")}</button>
				</div>
				<label class="da-set-label">${__("Model")}
					<input id="da-set-model" list="da-set-models" autocomplete="off" />
					<datalist id="da-set-models"></datalist>
				</label>
				<label class="da-set-label">${__("Base URL")}
					<input id="da-set-url" autocomplete="off" />
				</label>
				<p class="da-set-hint">${__("Each user has one settings document. Use + to add OpenAI, Claude, Groq, and so on, then switch with the list above.")}</p>
				<div class="da-set-actions">
					<button type="button" class="btn btn-default btn-sm da-test-settings">${__("Test")}</button>
					<button type="button" class="btn btn-primary btn-sm da-save-settings">${__("Save")}</button>
				</div>
			</div>
			<div class="desk-assistant-body">
				<div class="desk-assistant-messages" id="desk-assistant-messages">
					${desk_assistant.empty_state_html()}
				</div>
				<button type="button" id="da-scroll-bottom" class="da-scroll-bottom" title="${__("Scroll to bottom")}" aria-label="${__("Scroll to bottom")}" hidden>${desk_assistant.ICONS.arrow_down}</button>
			</div>
			<div class="desk-assistant-footer">
				<div class="desk-assistant-composer" id="desk-assistant-composer">
					<div class="da-image-previews" id="da-image-previews" hidden></div>
					<textarea id="desk-assistant-input" rows="2" placeholder="${__("Ask anything or paste an image…")}"></textarea>
					<div class="desk-assistant-footer-actions">
						<input id="da-image-input" type="file" accept="image/png,image/jpeg,image/webp,image/gif" multiple hidden />
						<button type="button" class="da-icon-btn da-attach-image" title="${__("Attach image (or paste/drop)")}" aria-label="${__("Attach image")}">${desk_assistant.ICONS.image}</button>
						<span class="da-footer-hint">${__("Enter to send")}</span>
						<button type="button" class="da-composer-stop da-stop" title="${__("Stop generating")}" aria-label="${__("Stop")}" hidden>${desk_assistant.ICONS.stop}</button>
						<button type="button" class="da-composer-send da-send" title="${__("Send")}" aria-label="${__("Send")}">${desk_assistant.ICONS.send}</button>
					</div>
				</div>
			</div>
		</div>
		<button type="button" id="desk-assistant-tab" class="desk-assistant-tab" title="${__("Open Assistant")}">${__("Assistant")}</button>
	`;
	const $nodes = $(html);
	const $main = $(".main-section");
	if ($main.length) {
		$nodes.insertAfter($main);
	} else {
		$nodes.appendTo("body");
	}
	document.documentElement.style.setProperty("--desk-assistant-width", `${width}px`);
};

desk_assistant.apply_layout = function (width, collapsed) {
	const w = desk_assistant.clamp_width(width);
	const was_collapsed = $("#desk-assistant-panel").hasClass("is-collapsed");
	document.documentElement.style.setProperty("--desk-assistant-width", `${w}px`);
	$("body").addClass("desk-assistant-docked");
	$("body").toggleClass("desk-assistant-open", !collapsed);
	$("body").toggleClass("desk-assistant-collapsed", !!collapsed);
	$("#desk-assistant-panel").toggleClass("is-collapsed", !!collapsed);
	$("#desk-assistant-tab").toggleClass("is-visible", !!collapsed);
	desk_assistant.write_local(w, !!collapsed);
	desk_assistant.schedule_save(w, collapsed);
	if (was_collapsed && !collapsed) {
		desk_assistant.schedule_charts(true);
	}
};

desk_assistant.clamp_width = function (width) {
	const max = Math.max(desk_assistant.MIN_WIDTH, Math.floor(window.innerWidth * 0.5));
	return Math.min(max, Math.max(desk_assistant.MIN_WIDTH, parseInt(width, 10) || desk_assistant.DEFAULT_WIDTH));
};

desk_assistant.schedule_save = function (width, collapsed) {
	const payload = { width: width, collapsed: collapsed ? 1 : 0 };
	const last = desk_assistant._last_prefs;
	if (last && last.width === payload.width && last.collapsed === payload.collapsed) {
		return;
	}
	clearTimeout(desk_assistant._save_timer);
	desk_assistant._save_timer = setTimeout(function () {
		frappe.call({
			method: "desk_assistant.api.sidebar.save_prefs",
			args: payload,
			freeze: false,
			callback: function () {
				desk_assistant._last_prefs = payload;
			},
		});
	}, 600);
};

desk_assistant.get_context = function () {
	const route = (frappe.get_route && frappe.get_route()) || [];
	const ctx = {
		route: window.location.pathname,
		doctype: null,
		name: null,
	};
	if (Array.isArray(route) && route.length) {
		ctx.route = route.join("/");
		if (route[0] === "Form" && route[1] && route[2]) {
			ctx.doctype = route[1];
			ctx.name = route[2];
		}
	}
	return ctx;
};

desk_assistant.update_context = function () {
	const $el = $("#desk-assistant-context");
	if (!$el.length) {
		return;
	}
	if (
		$("#desk-assistant-panel").hasClass("is-settings") ||
		$("#desk-assistant-panel").hasClass("is-history")
	) {
		$el.removeClass("is-visible").empty();
		return;
	}
	const ctx = desk_assistant.get_context();
	if (ctx.doctype === "AI Chat Session" && (ctx.name || desk_assistant.session_title)) {
		const label = desk_assistant.session_title || ctx.name;
		$el.addClass("is-visible").text(__("This chat: {0}", [label]));
		return;
	}
	if (ctx.doctype && ctx.name && desk_assistant.SKIP_CONTEXT.indexOf(ctx.doctype) === -1) {
		const label = ctx.doctype === ctx.name ? ctx.doctype : `${ctx.doctype} ${ctx.name}`;
		$el.addClass("is-visible").text(__("This document: {0}", [label]));
	} else if (desk_assistant.session_title) {
		$el.addClass("is-visible").text(__("This chat: {0}", [desk_assistant.session_title]));
	} else {
		$el.removeClass("is-visible").empty();
	}
};

desk_assistant.clear_empty = function () {
	$("#desk-assistant-messages .desk-assistant-empty").remove();
};

desk_assistant.error_text = function (r) {
	const json = (r && r.responseJSON) || {};
	const parsed = desk_assistant.server_message(json);
	if (parsed) {
		return parsed;
	}
	if (json && typeof json.exc === "string" && json.exc) {
		const first = json.exc.split("\n")[0].replace(/^[^:]*:\s*/, "");
		if (first) {
			return first;
		}
	}
	if (typeof json.exception === "string" && json.exception) {
		return json.exception.split("\n")[0].replace(/^[^:]*:\s*/, "");
	}
	if (r && typeof r.message === "string") {
		return r.message;
	}
	return __("Could not send. Check your key in User AI Settings.");
};

desk_assistant.parse_json_silent = function (raw) {
	try {
		return JSON.parse(raw || "");
	} catch (e) {
		return {};
	}
};

desk_assistant.server_message = function (json) {
	try {
		let raw = json && json._server_messages;
		if (!raw) {
			return "";
		}
		const arr = typeof raw === "string" ? JSON.parse(raw) : raw;
		const first = arr && arr[0];
		const obj = typeof first === "string" ? JSON.parse(first) : first;
		let msg = (obj && obj.message) || "";
		return String(msg)
			.replace(/<[^>]+>/g, " ")
			.replace(/\s+/g, " ")
			.trim();
	} catch (e) {
		return "";
	}
};

desk_assistant._doc_links = desk_assistant._doc_links || {};

desk_assistant.merge_citations = function (rows) {
	(rows || []).forEach(function (row) {
		if (row && row.name && row.desk_path) {
			desk_assistant._doc_links[row.name] = row.desk_path;
		}
	});
};

desk_assistant.escape_regex = function (text) {
	return String(text || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
};

desk_assistant.DESK_PATH_TAIL = "\\(\\s*\\/(?:desk|app)\\/[^\\)\\n]+\\)";

desk_assistant.linkify_docs = function (text) {
	let out = String(text || "");
	out = out.replace(
		/\*\*([^*\n]+)\*\*\s*\(\s*(\/(?:desk|app)\/[^)\n]+)\)/g,
		"**[$1]($2)**"
	);
	out = out.replace(
		/\[([^\]\n]+)\]\((\/(?:desk|app)\/[^)\n]+)\)\s*\(\s*\/(?:desk|app)\/[^)\n]+\)/g,
		"[$1]($2)"
	);
	const links = desk_assistant._doc_links || {};
	const names = Object.keys(links)
		.filter(function (name) {
			return name && links[name] && out.indexOf(name) !== -1;
		})
		.sort(function (a, b) {
			return b.length - a.length;
		});
	if (!names.length) {
		return out;
	}
	const combined = new RegExp(
		"(" +
		names
			.map(function (name) {
				return desk_assistant.escape_regex(name);
			})
			.join("|") +
		")(?:" +
		"\\s*" +
		desk_assistant.DESK_PATH_TAIL +
		")?",
		"g"
	);
	const protected_re =
		/(\[[^\]\n]+\]\([^)\n]+\)|`[^`\n]+`|\/(?:desk|app)\/[A-Za-z0-9._~\-/%]+|https?:\/\/[^\s)\n]+)/g;
	const parts = out.split(protected_re);
	for (let i = 0; i < parts.length; i += 2) {
		if (!parts[i]) {
			continue;
		}
		parts[i] = parts[i].replace(combined, function (_m, matched_name) {
			const path = links[matched_name];
			return path ? "[" + matched_name + "](" + path + ")" : _m;
		});
	}
	out = parts.join("");
	out = out.replace(
		/\[([^\]\n]+)\]\((\/(?:desk|app)\/[^)\n]+)\)\s*\(\s*\/(?:desk|app)\/[^)\n]+\)/g,
		"[$1]($2)"
	);
	return out;
};

desk_assistant.desk_href_label = function (path) {
	try {
		const parts = decodeURIComponent(String(path || ""))
			.split("/")
			.filter(Boolean);
		return parts.length ? parts[parts.length - 1] : path;
	} catch (e) {
		return path;
	}
};

desk_assistant.doc_anchor = function (href, label) {
	const raw = String(href || "")
		.replace(/&amp;/g, "&")
		.replace(/&quot;/g, '"')
		.replace(/&#39;|&#x27;/g, "'")
		.replace(/&lt;/g, "<")
		.replace(/&gt;/g, ">")
		.trim()
		.replace(/ /g, "%20");
	const is_desk = raw.indexOf("/desk/") === 0 || raw.indexOf("/app/") === 0;
	const is_ext = /^https?:\/\//i.test(raw);
	if ((!is_desk && !is_ext) || /["'<>\\\s\u0000-\u001f]/.test(raw)) {
		return label != null && String(label).trim()
			? String(label)
			: desk_assistant.escape_html(raw);
	}
	const text =
		label != null && String(label).trim()
			? String(label)
			: desk_assistant.escape_html(desk_assistant.desk_href_label(raw));
	const cls = is_desk ? ' class="desk-assistant-doc-link"' : "";
	const rel = is_ext ? ' target="_blank" rel="noopener noreferrer"' : "";
	return "<a" + cls + ' href="' + desk_assistant.escape_html(raw) + '"' + rel + ">" + text + "</a>";
};

desk_assistant.open_desk_path = function (href) {
	const url = String(href || "");
	let path = url;
	try {
		path = new URL(url, window.location.origin).pathname;
	} catch (e) {
		path = url.split("?")[0];
	}
	if (!path || (path.indexOf("/desk/") !== 0 && path.indexOf("/app/") !== 0)) {
		return false;
	}
	if (frappe.set_route) {
		frappe.set_route(path);
		return true;
	}
	window.location.href = path;
	return true;
};

desk_assistant.escape_html = function (text) {
	return String(text == null ? "" : text).replace(/[&<>"']/g, function (ch) {
		return {
			"&": "&amp;",
			"<": "&lt;",
			">": "&gt;",
			'"': "&quot;",
			"'": "&#39;",
		}[ch];
	});
};

desk_assistant.format_inline = function (text) {
	let html = desk_assistant.escape_html(text);
	html = html.replace(/`([^`\n]+)`/g, "<code>$1</code>");
	html = html.replace(
		/\[([^\]\n]+)\]\(\s*<?(\/(?:desk|app)\/[^)>\n]+|https?:\/\/[^)\s\n]+)>?\s*\)/g,
		function (_m, label, href) {
			return desk_assistant.doc_anchor(href.trim(), label);
		}
	);
	html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
	html = html.replace(/__(.+?)__/g, "<strong>$1</strong>");
	html = html.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
	html = html.replace(/\s*\(\s*\/(?:desk|app)\/[^)\n]+\)/g, "");
	html = html.replace(/\(\s*<a class="desk-assistant-doc-link"[^>]*>[^<\n]*<\/a>\s*\)/g, "");
	html = html.replace(/(^|[^"'>])(\/(?:desk|app)\/[A-Za-z0-9._~\-/%]+)/g, function (_m, prefix, path) {
		return prefix + desk_assistant.doc_anchor(path);
	});
	return html;
};

desk_assistant._is_table_sep = function (line) {
	return /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(String(line || "").trim());
};

desk_assistant._is_table_row = function (line) {
	const t = String(line || "").trim();
	return t.indexOf("|") !== -1 && t.split("|").length >= 3;
};

desk_assistant._split_table_row = function (line) {
	let t = String(line || "").trim();
	if (t.charAt(0) === "|") {
		t = t.slice(1);
	}
	if (t.charAt(t.length - 1) === "|") {
		t = t.slice(0, -1);
	}
	return t.split("|").map(function (cell) {
		return cell.trim();
	});
};

desk_assistant.CHART_TYPES = { bar: 1, line: 1, pie: 1, donut: 1 };
desk_assistant.MAX_CHART_POINTS = 16;

desk_assistant.parse_number = function (raw) {
	if (raw == null) {
		return null;
	}
	let s = String(raw).trim();
	if (!s) {
		return null;
	}
	s = s.replace(/,/g, "").replace(/[%₹$€£]/g, "");
	const n = Number(s);
	return Number.isFinite(n) ? n : null;
};

desk_assistant.parse_chart_json = function (raw) {
	const s = String(raw || "").trim();
	if (!s) {
		return null;
	}
	try {
		return JSON.parse(s);
	} catch (e) {
		const start = s.indexOf("{");
		const end = s.lastIndexOf("}");
		if (start >= 0 && end > start) {
			try {
				return JSON.parse(s.slice(start, end + 1));
			} catch (err) {
				return null;
			}
		}
	}
	return null;
};

desk_assistant.normalize_chart_spec = function (raw) {
	let spec = raw;
	if (typeof raw === "string") {
		spec = desk_assistant.parse_chart_json(raw);
	}
	if (!spec || typeof spec !== "object") {
		return null;
	}
	const type = String(spec.type || "bar").toLowerCase();
	if (!desk_assistant.CHART_TYPES[type]) {
		return null;
	}
	let labels = spec.labels;
	let values = spec.values;
	if ((!Array.isArray(values) || !Array.isArray(labels)) && spec.datasets && spec.datasets[0]) {
		values = values || spec.datasets[0].values;
		labels = labels || spec.datasets[0].labels;
	}
	if (!Array.isArray(labels) || !Array.isArray(values)) {
		return null;
	}
	const n = Math.min(labels.length, values.length, desk_assistant.MAX_CHART_POINTS);
	const max_lab = type === "pie" || type === "donut" ? 28 : 14;
	const out_labels = [];
	const full_labels = [];
	const out_values = [];
	for (let i = 0; i < n; i++) {
		const v = desk_assistant.parse_number(values[i]);
		if (v == null) {
			continue;
		}
		const clean = String(labels[i] == null ? "" : labels[i]).replace(/[*`<>]/g, "").trim();
		const full = clean || String(i + 1);
		let lab = full;
		if (lab.length > max_lab) {
			lab = lab.slice(0, max_lab - 1) + "…";
		}
		full_labels.push(full);
		out_labels.push(lab);
		out_values.push(v);
	}
	if (out_values.length < 2) {
		return null;
	}
	return {
		type: type,
		title: String(spec.title || "").slice(0, 80),
		labels: out_labels,
		full_labels: Array.isArray(spec.full_labels) && spec.full_labels.length === out_values.length ? spec.full_labels : full_labels,
		values: out_values,
	};
};

desk_assistant.chart_placeholder = function (spec) {
	return (
		'<div class="desk-assistant-chart" data-spec="' +
		encodeURIComponent(JSON.stringify(spec)) +
		'"></div>'
	);
};

desk_assistant.strip_chart_fences = function (text) {
	return String(text || "").replace(/```chart[^\n]*\n[\s\S]*?(```|$)/g, "\n");
};

desk_assistant._is_numeric_cell = function (raw) {
	const s = String(raw || "").trim();
	return Boolean(s) && /^[-+]?[₹$€£]?\s*\d[\d,]*(?:\.\d+)?%?$/.test(s);
};

desk_assistant.format_table = function (lines) {
	const rows = [];
	for (let i = 0; i < lines.length; i++) {
		if (desk_assistant._is_table_sep(lines[i])) {
			continue;
		}
		rows.push(desk_assistant._split_table_row(lines[i]));
	}
	if (!rows.length) {
		return "";
	}
	const width = rows[0].length;
	const num_cols = [];
	for (let c = 0; c < width; c++) {
		let hits = 0;
		let total = 0;
		for (let r = 1; r < rows.length; r++) {
			const cell = (rows[r][c] || "").trim();
			if (!cell) {
				continue;
			}
			total += 1;
			if (desk_assistant._is_numeric_cell(cell)) {
				hits += 1;
			}
		}
		num_cols[c] = total > 0 && hits === total;
	}
	let html = '<table class="desk-assistant-table"><thead><tr>';
	for (let c = 0; c < width; c++) {
		const cls = num_cols[c] ? ' class="da-num"' : "";
		html += "<th" + cls + ">" + desk_assistant.format_inline(rows[0][c] || "") + "</th>";
	}
	html += "</tr></thead><tbody>";
	for (let r = 1; r < rows.length; r++) {
		html += "<tr>";
		for (let c = 0; c < width; c++) {
			const cls = num_cols[c] ? ' class="da-num"' : "";
			html += "<td" + cls + ">" + desk_assistant.format_inline(rows[r][c] || "") + "</td>";
		}
		html += "</tr>";
	}
	html += "</tbody></table>";
	return '<div class="desk-assistant-table-wrap">' + html + "</div>";
};

desk_assistant._is_table_start = function (lines, i) {
	return (
		i + 1 < lines.length &&
		desk_assistant._is_table_row(lines[i]) &&
		desk_assistant._is_table_sep(lines[i + 1])
	);
};

desk_assistant._heading_match = function (line) {
	return String(line || "").match(/^(#{1,6})\s+(.+?)\s*$/);
};

desk_assistant._is_hr = function (line) {
	return /^(\*\s*){3,}$|^(-{3,})\s*$|^_{3,}\s*$/.test(String(line || "").trim());
};

desk_assistant._is_ul = function (line) {
	return /^\s*[-*+]\s+\S/.test(String(line || ""));
};

desk_assistant._is_ol = function (line) {
	return /^\s*\d+[.)]\s+\S/.test(String(line || ""));
};

desk_assistant.format_heading = function (line) {
	const m = desk_assistant._heading_match(line);
	if (!m) {
		return "";
	}
	const level = Math.min(Math.max(m[1].length, 1), 4);
	return (
		"<h" +
		level +
		' class="desk-assistant-h">' +
		desk_assistant.format_inline(m[2]) +
		"</h" +
		level +
		">"
	);
};

desk_assistant.format_markdown = function (text) {
	const lines = String(text || "").split("\n");
	const out = [];
	let i = 0;
	while (i < lines.length) {
		if (desk_assistant._is_table_start(lines, i)) {
			const block = [lines[i], lines[i + 1]];
			i += 2;
			while (i < lines.length && desk_assistant._is_table_row(lines[i])) {
				block.push(lines[i]);
				i += 1;
			}
			out.push(desk_assistant.format_table(block));
			continue;
		}
		if (desk_assistant._heading_match(lines[i])) {
			out.push(desk_assistant.format_heading(lines[i]));
			i += 1;
			continue;
		}
		if (desk_assistant._is_hr(lines[i])) {
			out.push('<hr class="desk-assistant-hr">');
			i += 1;
			continue;
		}
		if (desk_assistant._is_ul(lines[i])) {
			const items = [];
			while (i < lines.length && desk_assistant._is_ul(lines[i])) {
				items.push(
					"<li>" +
					desk_assistant.format_inline(String(lines[i]).replace(/^\s*[-*+]\s+/, "")) +
					"</li>"
				);
				i += 1;
			}
			out.push('<ul class="desk-assistant-list">' + items.join("") + "</ul>");
			continue;
		}
		if (desk_assistant._is_ol(lines[i])) {
			const items = [];
			while (i < lines.length && desk_assistant._is_ol(lines[i])) {
				items.push(
					"<li>" +
					desk_assistant.format_inline(String(lines[i]).replace(/^\s*\d+[.)]\s+/, "")) +
					"</li>"
				);
				i += 1;
			}
			out.push('<ol class="desk-assistant-list">' + items.join("") + "</ol>");
			continue;
		}
		const chunk = [];
		while (
			i < lines.length &&
			!desk_assistant._is_table_start(lines, i) &&
			!desk_assistant._heading_match(lines[i]) &&
			!desk_assistant._is_hr(lines[i]) &&
			!desk_assistant._is_ul(lines[i]) &&
			!desk_assistant._is_ol(lines[i])
		) {
			chunk.push(lines[i]);
			i += 1;
		}
		if (chunk.length) {
			out.push(desk_assistant.format_inline(chunk.join("\n")));
		}
	}
	return out.join("\n");
};

desk_assistant.format_reply = function (text, opts) {
	const live = !!(opts && opts.live);
	const src = String(text || "");
	if (live) {
		return desk_assistant.format_markdown(
			desk_assistant.linkify_docs(desk_assistant.strip_chart_fences(src))
		);
	}
	const parts = [];
	const re = /```([A-Za-z0-9_-]*)[^\n]*\n([\s\S]*?)```/g;
	let last = 0;
	let match;
	while ((match = re.exec(src))) {
		if (match.index > last) {
			parts.push({ kind: "md", text: src.slice(last, match.index) });
		}
		const lang = (match[1] || "").toLowerCase();
		if (lang === "chart") {
			parts.push({ kind: "chart", json: match[2] });
		} else {
			parts.push({ kind: "code", lang: lang, text: match[2] });
		}
		last = match.index + match[0].length;
	}
	if (last < src.length) {
		parts.push({ kind: "md", text: src.slice(last) });
	}
	if (!parts.length) {
		return desk_assistant.format_markdown(desk_assistant.linkify_docs(src));
	}
	return parts
		.map(function (part) {
			if (part.kind === "chart") {
				const spec = desk_assistant.normalize_chart_spec(part.json);
				return spec ? desk_assistant.chart_placeholder(spec) : "";
			}
			if (part.kind === "code") {
				const body = desk_assistant.escape_html(String(part.text || "").replace(/\n$/, ""));
				const lang = desk_assistant.escape_html(part.lang || "");
				return (
					'<div class="da-code-wrap">' +
					'<div class="da-code-head">' +
					'<span class="da-code-lang">' +
					(lang || desk_assistant.escape_html(__("code"))) +
					"</span>" +
					'<button type="button" class="da-icon-btn da-code-copy" title="' +
					desk_assistant.escape_html(__("Copy code")) +
					'" aria-label="' +
					desk_assistant.escape_html(__("Copy code")) +
					'">' +
					desk_assistant.ICONS.copy +
					"</button>" +
					"</div>" +
					'<pre class="desk-assistant-code"><code>' +
					body +
					"</code></pre>" +
					"</div>"
				);
			}
			return desk_assistant.format_markdown(desk_assistant.linkify_docs(part.text));
		})
		.join("\n");
};

desk_assistant.CHART_COLORS = [
	"#2490ef",
	"#10b981",
	"#6366f1",
	"#f59e0b",
	"#ec4899",
	"#06b6d4",
	"#8b5cf6",
	"#ef4444",
];

desk_assistant.chart_height = function (el, spec) {
	const w = Math.max(240, el.clientWidth || el.offsetWidth || 280);
	if (spec.type === "pie" || spec.type === "donut") {
		return Math.round(Math.min(320, Math.max(240, w * 0.78)));
	}
	return Math.round(Math.min(280, Math.max(220, w * 0.56)));
};

desk_assistant.chart_legend = function (spec) {
	const wrap = document.createElement("div");
	wrap.className = "desk-assistant-chart-legend";
	const total = spec.values.reduce(function (sum, v) {
		return sum + Math.max(0, Number(v) || 0);
	}, 0);
	const names = spec.full_labels && spec.full_labels.length === spec.labels.length ? spec.full_labels : spec.labels;
	spec.values.forEach(function (value, i) {
		const item = document.createElement("div");
		item.className = "desk-assistant-chart-legend-item";
		const swatch = document.createElement("span");
		swatch.className = "desk-assistant-chart-swatch";
		swatch.style.background = desk_assistant.CHART_COLORS[i % desk_assistant.CHART_COLORS.length];
		const name = document.createElement("span");
		name.className = "desk-assistant-chart-legend-label";
		name.textContent = names[i] || "";
		name.title = names[i] || "";
		const val = document.createElement("span");
		val.className = "desk-assistant-chart-legend-val";
		const num = Number(value);
		const pct = total > 0 && num >= 0 ? " (" + ((num / total) * 100).toFixed(1) + "%)" : "";
		val.textContent = num.toLocaleString() + pct;
		item.appendChild(swatch);
		item.appendChild(name);
		item.appendChild(val);
		wrap.appendChild(item);
	});
	return wrap;
};

desk_assistant.download_chart_svg = function (el, title) {
	const svg = el && el.querySelector("svg");
	if (!svg) {
		return;
	}
	try {
		const xml = new XMLSerializer().serializeToString(svg);
		const blob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
		const url = URL.createObjectURL(blob);
		const a = document.createElement("a");
		const safe = String(title || "chart")
			.toLowerCase()
			.replace(/[^a-z0-9]+/g, "-")
			.replace(/^-|-$/g, "") || "chart";
		a.href = url;
		a.download = safe + ".svg";
		document.body.appendChild(a);
		a.click();
		document.body.removeChild(a);
		setTimeout(function () {
			URL.revokeObjectURL(url);
		}, 1000);
	} catch (e) {
		// ignore export errors
	}
};

desk_assistant.chart_header = function (el, spec) {
	const bar = document.createElement("div");
	bar.className = "desk-assistant-chart-header";
	const title = document.createElement("div");
	title.className = "desk-assistant-chart-title";
	title.textContent = spec.title || __("Chart");
	bar.appendChild(title);

	const tools = document.createElement("div");
	tools.className = "desk-assistant-chart-tools";
	["bar", "line", "pie", "donut"].forEach(function (kind) {
		const btn = document.createElement("button");
		btn.type = "button";
		btn.className = "da-chart-type" + (spec.type === kind ? " is-active" : "");
		btn.textContent = kind.charAt(0).toUpperCase() + kind.slice(1);
		btn.title = __("Switch to {0} chart", [kind]);
		btn.addEventListener("click", function (e) {
			e.preventDefault();
			if (spec.type === kind) {
				return;
			}
			const next = Object.assign({}, spec, { type: kind });
			el.setAttribute("data-spec", encodeURIComponent(JSON.stringify(next)));
			desk_assistant.mount_charts($(el).parent(), true);
		});
		tools.appendChild(btn);
	});
	const dl = document.createElement("button");
	dl.type = "button";
	dl.className = "da-chart-dl";
	dl.textContent = "↓";
	dl.title = __("Download SVG");
	dl.addEventListener("click", function (e) {
		e.preventDefault();
		desk_assistant.download_chart_svg(el, spec.title);
	});
	tools.appendChild(dl);
	bar.appendChild(tools);
	return bar;
};

desk_assistant.unmount_chart = function (el) {
	if (el && el._daChart && typeof el._daChart.destroy === "function") {
		try {
			el._daChart.destroy();
		} catch (e) {
			// ignore
		}
	}
	if (el) {
		el._daChart = null;
		el.removeAttribute("data-mounted");
	}
};

desk_assistant.chart_needs_mount = function (el, force) {
	if (!el) {
		return false;
	}
	if (force || !el.getAttribute("data-mounted")) {
		return true;
	}
	const svg = el.querySelector("svg");
	if (!svg) {
		return true;
	}
	const box = svg.getBoundingClientRect();
	if (box.height < 48) {
		return true;
	}
	const avail = el.clientWidth || el.offsetWidth;
	return avail > 80 && box.width < avail * 0.75;
};

desk_assistant.schedule_charts = function (force) {
	desk_assistant._chart_force = !!(force || desk_assistant._chart_force);
	if (desk_assistant._chart_frame) {
		return;
	}
	desk_assistant._chart_frame = requestAnimationFrame(function () {
		desk_assistant._chart_frame = null;
		const force_now = desk_assistant._chart_force;
		desk_assistant._chart_force = false;
		desk_assistant.mount_charts($("#desk-assistant-messages"), force_now);
	});
};

desk_assistant.mount_charts = function ($root, force) {
	if (!$root || !frappe.Chart) {
		return;
	}
	let retry = false;
	$root.find(".desk-assistant-chart").each(function () {
		const el = this;
		if (!el.offsetWidth) {
			retry = true;
			return;
		}
		if (!desk_assistant.chart_needs_mount(el, force)) {
			return;
		}
		let spec = null;
		try {
			spec = desk_assistant.normalize_chart_spec(
				JSON.parse(decodeURIComponent(el.getAttribute("data-spec") || ""))
			);
		} catch (e) {
			return;
		}
		if (!spec) {
			return;
		}
		desk_assistant.unmount_chart(el);
		const pie = spec.type === "pie" || spec.type === "donut";
		el.innerHTML = "";
		el.appendChild(desk_assistant.chart_header(el, spec));
		const host = document.createElement("div");
		host.className = "desk-assistant-chart-host";
		el.appendChild(host);
		const draw_w = Math.max((el.clientWidth || 0) - 16, 220);
		host.style.width = draw_w + "px";
		const full_map = {};
		(spec.labels || []).forEach(function (short_lab, idx) {
			if (spec.full_labels && spec.full_labels[idx]) {
				full_map[short_lab] = spec.full_labels[idx];
			}
		});
		const args = {
			title: "",
			data: {
				labels: spec.labels,
				datasets: [{ name: spec.title || __("Value"), values: spec.values }],
			},
			type: spec.type,
			height: desk_assistant.chart_height(el, spec),
			colors: desk_assistant.CHART_COLORS,
			isNavigable: false,
			showLegend: false,
			truncateLegends: true,
			tooltipOptions: {
				formatTooltipX: function (d) {
					return full_map[d] || d;
				},
				formatTooltipY: function (d) {
					return typeof d === "number" ? d.toLocaleString() : d;
				},
			},
		};
		if (spec.type === "bar" || spec.type === "line") {
			args.axisOptions = { xAxisMode: "tick", yAxisMode: "span", shortenYAxisNumbers: 1 };
			args.barOptions = { spaceRatio: spec.labels.length > 8 ? 0.42 : 0.28 };
			args.lineOptions = { hideDots: spec.labels.length > 10, regionFill: 1, dotSize: 4 };
		}
		try {
			el._daChart = new frappe.Chart(host, args);
			if (pie) {
				el.appendChild(desk_assistant.chart_legend(spec));
			}
			el.setAttribute("data-mounted", "1");
			if (host.offsetWidth < 40) {
				retry = true;
			}
		} catch (err) {
			desk_assistant.unmount_chart(el);
			retry = true;
		}
	});
	if (retry) {
		desk_assistant._chart_retries = (desk_assistant._chart_retries || 0) + 1;
		if (desk_assistant._chart_retries > 8) {
			return;
		}
		clearTimeout(desk_assistant._chart_retry);
		desk_assistant._chart_retry = setTimeout(function () {
			desk_assistant.mount_charts($("#desk-assistant-messages"), true);
		}, 120);
	} else {
		desk_assistant._chart_retries = 0;
	}
	desk_assistant.schedule_scroll();
};

desk_assistant.is_error_reply = function (text) {
	const s = String(text || "").trim().toLowerCase();
	if (!s) {
		return false;
	}
	return (
		s === "(stopped)" ||
		s === "stopped." ||
		s.indexOf("rate limit") !== -1 ||
		s.indexOf("could not complete this reply") !== -1 ||
		s.indexOf("could not send.") !== -1 ||
		s.indexOf("could not reach the provider") !== -1 ||
		s.indexOf("provider error") !== -1 ||
		s.indexOf("provider timed out") !== -1 ||
		s.indexOf("api key was rejected") !== -1
	);
};

desk_assistant.prompt_for_bubble = function ($el) {
	if (!$el || !$el.length) {
		return "";
	}
	if ($el.hasClass("user")) {
		const raw = $el.attr("data-raw-text");
		if (raw != null && String(raw).trim()) {
			return String(raw).trim();
		}
		const $body = $el.find(".da-user-pill, .da-user-text").first();
		return ($body.length ? $body.text() : $el.text() || "").trim();
	}
	const explicit = ($el.attr("data-prompt") || "").trim();
	if (explicit) {
		return explicit;
	}
	const $prev = $el.prevAll(".desk-assistant-bubble.user").first();
	return $prev.length ? desk_assistant.prompt_for_bubble($prev) : "";
};

desk_assistant.make_copy_icon_btn = function (text, extra_cls) {
	const $copy = $("<button type='button'>")
		.addClass("da-icon-btn " + (extra_cls || ""))
		.html(desk_assistant.ICONS.copy)
		.attr("title", __("Copy"))
		.attr("aria-label", __("Copy"))
		.on("click", function (e) {
			e.preventDefault();
			e.stopPropagation();
			frappe.utils.copy_to_clipboard(text || "");
			$copy
				.html(desk_assistant.ICONS.check)
				.addClass("is-copied")
				.attr("title", __("Copied"));
			clearTimeout($copy.data("da-copy-t"));
			$copy.data(
				"da-copy-t",
				setTimeout(function () {
					$copy
						.html(desk_assistant.ICONS.copy)
						.removeClass("is-copied")
						.attr("title", __("Copy"));
				}, 1500)
			);
		});
	return $copy;
};

desk_assistant.paint_user = function ($el, text, opts) {
	const body = text || "";
	const images = ((opts && opts.images) || []).slice();
	$el.removeClass("is-editing");
	$el.attr("data-raw-text", body);
	$el.data("da-images", images);
	if (opts && opts.idx) {
		$el.attr("data-idx", opts.idx);
	}
	$el.empty();
	if (images.length) {
		const $imgs = $('<div class="da-user-images">');
		images.forEach(function (img) {
			const src =
				img.preview_url ||
				img.file_url ||
				(img.data ? "data:" + (img.mime_type || "image/png") + ";base64," + img.data : "");
			if (!src) {
				return;
			}
			$("<img>")
				.addClass("da-user-thumb")
				.attr("src", src)
				.attr("alt", img.name || __("Attached image"))
				.attr("title", img.name || __("Click to view"))
				.on("click", function () {
					desk_assistant.preview_image(src, img.name || __("Image"));
				})
				.appendTo($imgs);
		});
		$el.append($imgs);
	}
	if (body) {
		$("<div>").addClass("da-user-pill").text(body).appendTo($el);
	}
	const $bar = $('<div class="da-user-actions">');
	$bar.append(desk_assistant.make_copy_icon_btn(body, "da-user-copy"));
	$("<button type='button'>")
		.addClass("da-icon-btn da-user-retry")
		.html(desk_assistant.ICONS.retry)
		.attr("title", __("Retry from this message"))
		.attr("aria-label", __("Retry"))
		.prop("disabled", !!desk_assistant._busy)
		.on("click", function (e) {
			e.preventDefault();
			e.stopPropagation();
			desk_assistant.retry_user_bubble($el);
		})
		.appendTo($bar);
	$("<button type='button'>")
		.addClass("da-icon-btn da-user-edit")
		.html(desk_assistant.ICONS.edit)
		.attr("title", __("Edit message"))
		.attr("aria-label", __("Edit"))
		.prop("disabled", !!desk_assistant._busy)
		.on("click", function (e) {
			e.preventDefault();
			e.stopPropagation();
			desk_assistant.edit_user_bubble($el);
		})
		.appendTo($bar);
	$el.append($bar);
};

desk_assistant.preview_image = function (src, title) {
	if (!(window.frappe && frappe.ui && frappe.ui.Dialog)) {
		return;
	}
	const d = new frappe.ui.Dialog({
		title: title || __("Image"),
		size: "large",
		fields: [{ fieldtype: "HTML", fieldname: "img_html" }],
	});
	const $img = $("<img>")
		.attr("src", src)
		.attr("alt", title || "")
		.css({ maxWidth: "100%", maxHeight: "75vh", display: "block", margin: "0 auto", borderRadius: "8px" });
	d.fields_dict.img_html.$wrapper.empty().append($img);
	d.show();
};

desk_assistant.render_tool_drawer = function ($el, tools, opts) {
	const list = Array.isArray(tools) ? tools : [];
	const running = !!(opts && opts.running);
	const $existing = $el.find("> .da-tool-drawer");
	const was_open = $existing.length && $existing.attr("data-open") === "1";
	if (!list.length) {
		$existing.remove();
		return;
	}
	let total_ms = 0;
	let active_step = null;
	let err_count = 0;
	list.forEach(function (step) {
		if (step.duration_ms) {
			total_ms += Number(step.duration_ms) || 0;
		}
		if (step.running) {
			active_step = step;
		}
		if (step.error) {
			err_count += 1;
		}
	});

	let heading = "";
	if (active_step || running) {
		heading = active_step
			? __("Running {0}…", [active_step.label || active_step.tool || "tool"])
			: __("Running tools…");
	} else {
		const count_label =
			list.length === 1 ? __("Used 1 tool") : __("Used {0} tools", [String(list.length)]);
		const dur_label = total_ms > 0 ? " · " + (total_ms >= 1000 ? (total_ms / 1000).toFixed(1) + "s" : total_ms + "ms") : "";
		heading = count_label + dur_label;
	}

	const $drawer = $('<div class="da-tool-drawer">').attr("data-open", was_open ? "1" : "0");
	if (was_open) {
		$drawer.addClass("is-open");
	}
	if (active_step || running) {
		$drawer.addClass("is-running");
	}

	const $toggle = $('<button type="button" class="da-tool-toggle">')
		.attr("aria-expanded", was_open ? "true" : "false")
		.append($('<span class="da-tool-chevron">').html(desk_assistant.ICONS.chevron))
		.append(
			$('<span class="da-tool-state-ico">').html(
				active_step || running
					? '<span class="da-tool-spinner"></span>'
					: err_count && err_count === list.length
						? desk_assistant.ICONS.alert
						: desk_assistant.ICONS.check
			)
		)
		.append($('<span class="da-tool-heading">').text(heading));

	const $list = $('<div class="da-tool-list">');
	if (!was_open) {
		$list.attr("hidden", true);
	}

	list.forEach(function (step) {
		const has_args = step.args && Object.keys(step.args).length > 0;
		const $step = $('<div class="da-tool-step">');
		if (step.running) {
			$step.addClass("is-running");
		} else if (step.error) {
			$step.addClass("is-error");
		}
		const $head = $('<button type="button" class="da-tool-step-head">');
		$head.append(
			$('<span class="da-tool-step-ico">').html(
				step.running
					? '<span class="da-tool-spinner"></span>'
					: step.error
						? desk_assistant.ICONS.alert
						: desk_assistant.ICONS.check
			)
		);
		$head.append(
			$('<span class="da-tool-step-label">')
				.text(step.label || step.tool || "tool")
				.attr("title", step.label || step.tool || "")
		);
		const meta_parts = [];
		if (step.running) {
			meta_parts.push(__("running"));
		} else {
			if (step.summary) {
				meta_parts.push(step.summary);
			}
			if (step.duration_ms) {
				meta_parts.push(step.duration_ms + "ms");
			}
		}
		if (meta_parts.length) {
			$head.append($('<span class="da-tool-step-meta">').text(meta_parts.join(" · ")));
		}
		$step.append($head);

		if (has_args || step.summary) {
			const $detail = $('<div class="da-tool-step-detail" hidden>');
			if (has_args) {
				$detail.append($('<div class="da-tool-detail-k">').text(__("Arguments")));
				$detail.append(
					$('<pre class="da-tool-detail-pre">').text(JSON.stringify(step.args, null, 2))
				);
			}
			if (step.summary && !step.running) {
				$detail.append($('<div class="da-tool-detail-k">').text(__("Result")));
				$detail.append($('<div class="da-tool-detail-val">').text(step.summary));
			}
			$head.addClass("is-expandable").on("click", function (e) {
				e.preventDefault();
				const hidden = $detail.is("[hidden]");
				if (hidden) {
					$detail.removeAttr("hidden");
					$step.addClass("is-expanded");
				} else {
					$detail.attr("hidden", true);
					$step.removeClass("is-expanded");
				}
			});
			$step.append($detail);
		} else {
			$head.prop("disabled", true);
		}
		$list.append($step);
	});

	$toggle.on("click", function (e) {
		e.preventDefault();
		const open = $drawer.attr("data-open") === "1";
		const next = !open;
		$drawer.attr("data-open", next ? "1" : "0").toggleClass("is-open", next);
		$toggle.attr("aria-expanded", next ? "true" : "false");
		if (next) {
			$list.removeAttr("hidden");
		} else {
			$list.attr("hidden", true);
		}
	});

	$drawer.append($toggle).append($list);
	if ($existing.length) {
		$existing.replaceWith($drawer);
	} else {
		$el.prepend($drawer);
	}
};

desk_assistant.edit_user_bubble = function ($el) {
	if (desk_assistant._busy || !$el || !$el.length || $el.hasClass("is-editing")) {
		return;
	}
	const raw = desk_assistant.prompt_for_bubble($el);
	const idx = $el.attr("data-idx") || "";
	const orig_images = ($el.data("da-images") || []).slice();
	const edit_images = orig_images.slice();
	$el.addClass("is-editing").empty();

	const $editor = $('<div class="da-user-editor">');
	const $img_bar = $('<div class="da-image-previews">');
	const render_edit_images = function () {
		$img_bar.empty();
		if (!edit_images.length) {
			$img_bar.attr("hidden", true);
			return;
		}
		$img_bar.removeAttr("hidden");
		edit_images.forEach(function (img, i) {
			const src =
				img.preview_url ||
				img.file_url ||
				(img.data ? "data:" + (img.mime_type || "image/png") + ";base64," + img.data : "");
			if (!src) {
				return;
			}
			const $chip = $('<div class="da-img-chip">');
			$("<img>").attr("src", src).attr("alt", img.name || __("Image")).appendTo($chip);
			$('<button type="button" class="da-img-remove">')
				.html(desk_assistant.ICONS.close)
				.attr("title", __("Remove image"))
				.on("click", function (e) {
					e.preventDefault();
					edit_images.splice(i, 1);
					render_edit_images();
				})
				.appendTo($chip);
			$img_bar.append($chip);
		});
	};
	render_edit_images();
	$editor.append($img_bar);

	const $ta = $('<textarea class="da-user-edit-input" rows="2">')
		.val(raw)
		.attr("placeholder", __("Edit your message…"));
	const auto_size = function () {
		const el = $ta[0];
		if (!el) {
			return;
		}
		el.style.height = "auto";
		el.style.height = Math.min(180, Math.max(48, el.scrollHeight)) + "px";
	};
	const submit = function () {
		const next = ($ta.val() || "").trim();
		if (!next && !edit_images.length) {
			return;
		}
		desk_assistant.retry_user_bubble($el, next, edit_images);
	};
	const cancel = function () {
		desk_assistant.paint_user($el, raw, { idx: idx, images: orig_images });
	};
	$ta.on("input", auto_size).on("keydown", function (e) {
		if (e.key === "Enter" && !e.shiftKey) {
			e.preventDefault();
			submit();
		} else if (e.key === "Escape") {
			e.preventDefault();
			cancel();
		}
	});
	$editor.append($ta);

	const $actions = $('<div class="da-user-edit-actions">');
	$("<button type='button'>")
		.addClass("btn btn-default btn-xs da-user-edit-cancel")
		.text(__("Cancel"))
		.on("click", function (e) {
			e.preventDefault();
			cancel();
		})
		.appendTo($actions);
	$("<button type='button'>")
		.addClass("btn btn-primary btn-xs da-user-edit-save")
		.text(__("Save & Send"))
		.on("click", function (e) {
			e.preventDefault();
			submit();
		})
		.appendTo($actions);
	$editor.append($actions);
	$el.append($editor);
	auto_size();
	$ta.trigger("focus");
	try {
		const len = $ta.val().length;
		$ta[0].setSelectionRange(len, len);
	} catch (e) {
		// ignore
	}
};

desk_assistant.retry_user_bubble = function ($el, next_text, next_images) {
	if (desk_assistant._busy || !$el || !$el.length) {
		return;
	}
	const images = next_images != null ? next_images.slice() : ($el.data("da-images") || []).slice();
	const prompt = (
		next_text != null ? String(next_text) : desk_assistant.prompt_for_bubble($el)
	).trim();
	if (!prompt && !images.length) {
		return;
	}
	const from_idx = parseInt($el.attr("data-idx") || "0", 10) || 0;
	$el.nextAll(".desk-assistant-bubble").remove();
	desk_assistant.paint_user($el, prompt, { idx: from_idx || undefined, images: images });
	desk_assistant._$active_user = $el;
	const opts = from_idx > 0 ? { from_idx: from_idx } : { retry: true };
	if (images.length) {
		opts.images = images;
	}
	if (window.fetch) {
		desk_assistant.send_stream(prompt, opts);
	} else {
		desk_assistant.send_full(prompt, opts);
	}
};

desk_assistant.retry_bubble = function ($el) {
	if (desk_assistant._busy || !$el || !$el.length) {
		return;
	}
	if ($el.hasClass("user")) {
		desk_assistant.retry_user_bubble($el);
		return;
	}
	const $user = $el.prevAll(".desk-assistant-bubble.user").first();
	if ($user.length) {
		desk_assistant.retry_user_bubble($user);
		return;
	}
	const prompt = desk_assistant.prompt_for_bubble($el);
	if (!prompt) {
		return;
	}
	$el.nextAll(".desk-assistant-bubble").remove();
	$el.remove();
	desk_assistant._$active_user = desk_assistant.append_bubble("user", prompt);
	const opts = { retry: true };
	if (window.fetch) {
		desk_assistant.send_stream(prompt, opts);
	} else {
		desk_assistant.send_full(prompt, opts);
	}
};

desk_assistant.add_message_actions = function ($el, text, opts) {
	const is_error = !!(opts && opts.is_error) || desk_assistant.is_error_reply(text);
	$el.toggleClass("is-error", is_error);
	$el.find(".desk-assistant-actions, .desk-assistant-copy, .desk-assistant-retry").remove();
	const $bar = $('<div class="desk-assistant-actions">');
	$bar.append(desk_assistant.make_copy_icon_btn(text || "", "desk-assistant-copy"));

	if (is_error) {
		const $retry = $("<button type='button'>")
			.addClass("da-icon-btn desk-assistant-retry is-primary-retry")
			.html(desk_assistant.ICONS.retry)
			.attr("title", __("Retry failed message"))
			.attr("aria-label", __("Retry"))
			.prop("disabled", !!desk_assistant._busy)
			.on("click", function (e) {
				e.preventDefault();
				e.stopPropagation();
				desk_assistant.retry_bubble($el);
			});
		$bar.append($retry);
	}
	$el.append($bar);
};

desk_assistant.add_copy_button = function ($el, text, opts) {
	desk_assistant.add_message_actions($el, text, opts);
};

desk_assistant.paint_assistant = function ($el, text, opts) {
	const body = text || "";
	if (opts && opts.prompt) {
		$el.attr("data-prompt", opts.prompt);
	}
	$el.empty();
	if (opts && opts.tools && opts.tools.length) {
		desk_assistant.render_tool_drawer($el, opts.tools, { running: false });
	}
	$("<div>").addClass("desk-assistant-stream-body").html(desk_assistant.format_reply(body)).appendTo($el);
	desk_assistant.add_message_actions($el, body, opts);
	desk_assistant.schedule_charts();
};

desk_assistant.append_bubble = function (role, text, opts) {
	desk_assistant.clear_empty();
	const $el = $("<div>").addClass("desk-assistant-bubble " + role);
	$el.appendTo("#desk-assistant-messages");
	if (role === "assistant") {
		desk_assistant.paint_assistant($el, text || "", opts);
	} else {
		desk_assistant.paint_user($el, text || "", opts);
	}
	desk_assistant.scroll_messages();
	return $el;
};

desk_assistant.scroll_messages = function (force) {
	const box = document.getElementById("desk-assistant-messages");
	if (!box) {
		return;
	}
	if (!force && desk_assistant._user_scrolled_up) {
		desk_assistant.update_scroll_button();
		return;
	}
	box.scrollTop = box.scrollHeight;
	desk_assistant._user_scrolled_up = false;
	desk_assistant.update_scroll_button();
};

desk_assistant.update_scroll_button = function () {
	const box = document.getElementById("desk-assistant-messages");
	const btn = document.getElementById("da-scroll-bottom");
	if (!box || !btn) {
		return;
	}
	const dist = box.scrollHeight - box.scrollTop - box.clientHeight;
	const show = dist > 140;
	desk_assistant._user_scrolled_up = show;
	if (show) {
		btn.removeAttribute("hidden");
	} else {
		btn.setAttribute("hidden", "");
	}
};

desk_assistant.schedule_scroll = function (force) {
	desk_assistant.scroll_messages(force);
	requestAnimationFrame(function () {
		desk_assistant.scroll_messages(force);
		setTimeout(function () {
			desk_assistant.scroll_messages(force);
		}, 80);
		setTimeout(function () {
			desk_assistant.scroll_messages(force);
		}, 280);
	});
};

desk_assistant.set_busy = function (busy) {
	desk_assistant._busy = !!busy;
	$(".da-send").prop("hidden", !!busy).prop("disabled", !!busy);
	$(".desk-assistant-retry, .da-user-edit, .da-user-retry, .da-attach-image").prop("disabled", !!busy);
	$(".da-stop").prop("hidden", !busy);
	$("#desk-assistant-input").prop("disabled", !!busy);
};

desk_assistant.end_busy = function () {
	desk_assistant.set_busy(false);
	$("#desk-assistant-input").trigger("focus");
};

desk_assistant.stop = function () {
	desk_assistant.flush_typewriter();
	if (desk_assistant._abort) {
		const ctrl = desk_assistant._abort;
		desk_assistant._abort = null;
		ctrl.abort();
		return;
	}
	if (desk_assistant._pending_finish) {
		desk_assistant.finish_typed();
		return;
	}
	if (desk_assistant._$stream) {
		const partial = (desk_assistant._stream_text || "").trim();
		desk_assistant.finish_stream_bubble(partial || __("Stopped."), {
			is_error: !partial,
		});
	}
	if (desk_assistant._busy) {
		desk_assistant.end_busy();
	}
};

desk_assistant.reset_typewriter = function () {
	if (desk_assistant._type_timer) {
		clearTimeout(desk_assistant._type_timer);
		desk_assistant._type_timer = null;
	}
	desk_assistant._type_queue = "";
	desk_assistant._pending_finish = null;
};

desk_assistant.flush_typewriter = function () {
	if (desk_assistant._type_queue) {
		desk_assistant._stream_text += desk_assistant._type_queue;
		desk_assistant._type_queue = "";
		desk_assistant.render_stream_body();
	}
	if (desk_assistant._type_timer) {
		clearTimeout(desk_assistant._type_timer);
		desk_assistant._type_timer = null;
	}
};

desk_assistant.type_slice_len = function (q) {
	if (!q) {
		return 0;
	}
	// Calm, smooth reading pace (~80-130 chars/sec) that adapts gently for long tables.
	const cap = q.length > 1400 ? 10 : q.length > 600 ? 6 : q.length > 220 ? 4 : 2;
	if (q.length <= cap) {
		return q.length;
	}
	const ws = q.match(/^\s+/);
	if (ws) {
		return Math.min(ws[0].length, 2);
	}
	return cap;
};

desk_assistant.render_stream_body = function () {
	if (!desk_assistant._$stream) {
		return;
	}
	desk_assistant._$stream.find(".desk-assistant-status").hide();
	desk_assistant._$stream
		.find(".desk-assistant-stream-body")
		.html(desk_assistant.format_reply(desk_assistant._stream_text, { live: true }));
	desk_assistant.scroll_messages();
};

desk_assistant.pump_type = function () {
	if (desk_assistant._type_timer) {
		return;
	}
	const tick = function () {
		desk_assistant._type_timer = null;
		const q = desk_assistant._type_queue || "";
		if (!q) {
			if (desk_assistant._pending_finish) {
				desk_assistant.finish_typed();
			} else if (!desk_assistant._abort && desk_assistant._$stream) {
				const partial = (desk_assistant._stream_text || "").trim();
				desk_assistant.finish_stream_bubble(
					partial || __("Connection closed before the reply finished."),
					{ is_error: !partial }
				);
				desk_assistant.end_busy();
			}
			return;
		}
		const n = desk_assistant.type_slice_len(q);
		desk_assistant._type_queue = q.slice(n);
		desk_assistant._stream_text += q.slice(0, n);
		desk_assistant.render_stream_body();
		const delay = q.length > 1200 ? 20 : q.length > 400 ? 26 : 32;
		desk_assistant._type_timer = setTimeout(tick, delay);
	};
	tick();
};

desk_assistant.enqueue_type = function (text) {
	desk_assistant._type_queue = (desk_assistant._type_queue || "") + (text || "");
	desk_assistant.pump_type();
};

desk_assistant.finish_typed = function () {
	const finish = desk_assistant._pending_finish;
	if (!finish) {
		return;
	}
	desk_assistant._pending_finish = null;
	desk_assistant.reset_typewriter();
	if (finish.session) {
		desk_assistant.session = finish.session;
	}
	if (finish.provider || finish.model) {
		frappe.boot.desk_assistant = Object.assign({}, desk_assistant.boot(), {
			provider: finish.provider || desk_assistant.boot().provider,
			model: finish.model || desk_assistant.boot().model,
			has_api_key: true,
		});
		desk_assistant.refresh_header();
	}
	desk_assistant.finish_stream_bubble(finish.text || desk_assistant._stream_text || "", {
		tools: finish.tools || desk_assistant._stream_tools || [],
	});
	desk_assistant.end_busy();
};

desk_assistant.begin_stream_bubble = function (prompt) {
	desk_assistant.reset_typewriter();
	desk_assistant.clear_empty();
	desk_assistant._stream_text = "";
	desk_assistant._stream_tools = [];
	const $el = $("<div>").addClass("desk-assistant-bubble assistant is-streaming");
	if (prompt) {
		$el.attr("data-prompt", prompt);
	}
	$el.append($("<div>").addClass("desk-assistant-status").text(__("Thinking…")));
	$el.append($("<div>").addClass("desk-assistant-stream-body"));
	$el.appendTo("#desk-assistant-messages");
	desk_assistant._$stream = $el;
	return $el;
};

desk_assistant.finish_stream_bubble = function (text, opts) {
	desk_assistant.reset_typewriter();
	const $el = desk_assistant._$stream;
	desk_assistant._$stream = null;
	const tools = (opts && opts.tools) || desk_assistant._stream_tools || [];
	desk_assistant._stream_tools = [];
	if (!$el || !$el.length) {
		if (text) {
			desk_assistant.append_bubble("assistant", text, Object.assign({}, opts, { tools: tools }));
		}
		return;
	}
	$el.removeClass("is-streaming");
	$el.find(".desk-assistant-status").remove();
	if (tools.length) {
		desk_assistant.render_tool_drawer(
			$el,
			tools.map(function (t) {
				return Object.assign({}, t, { running: false });
			}),
			{ running: false }
		);
	}
	const body = text != null ? text : desk_assistant._stream_text || "";
	$el.find(".desk-assistant-stream-body").html(desk_assistant.format_reply(body));
	desk_assistant.add_message_actions($el, body, opts);
	desk_assistant.schedule_charts(true);
	desk_assistant.schedule_scroll();
};

desk_assistant.apply_stream_event = function (event) {
	if (!event || !event.type) {
		return;
	}
	if (event.type === "session" && event.session) {
		desk_assistant.session = event.session;
		if (desk_assistant._$active_user && desk_assistant._$active_user.length) {
			if (event.user_idx) {
				desk_assistant._$active_user.attr("data-idx", event.user_idx);
			}
			if (Array.isArray(event.user_images) && event.user_images.length) {
				desk_assistant.sync_user_image_urls(desk_assistant._$active_user, event.user_images);
			}
		}
		return;
	}
	if (event.type === "tool_start") {
		desk_assistant.reset_typewriter();
		if (!desk_assistant._$stream) {
			desk_assistant.begin_stream_bubble();
		}
		desk_assistant._stream_text = "";
		desk_assistant._$stream.find(".desk-assistant-stream-body").empty();
		desk_assistant._$stream.find(".desk-assistant-status").hide();
		desk_assistant._stream_tools = desk_assistant._stream_tools || [];
		desk_assistant._stream_tools.push({
			id: event.id || "tool_" + desk_assistant._stream_tools.length,
			tool: event.tool || "tool",
			label: event.label || event.tool || "tool",
			args: event.args || {},
			summary: "",
			duration_ms: 0,
			error: "",
			running: true,
		});
		desk_assistant.render_tool_drawer(desk_assistant._$stream, desk_assistant._stream_tools, {
			running: true,
		});
		desk_assistant.scroll_messages();
		return;
	}
	if (event.type === "tool_end") {
		if (!desk_assistant._$stream) {
			return;
		}
		desk_assistant._stream_tools = desk_assistant._stream_tools || [];
		let matched = false;
		for (let i = desk_assistant._stream_tools.length - 1; i >= 0; i--) {
			const row = desk_assistant._stream_tools[i];
			if (row.id === event.id || (row.running && row.tool === event.tool)) {
				row.running = false;
				row.label = event.label || row.label;
				row.args = event.args || row.args;
				row.summary = event.summary || "";
				row.duration_ms = event.duration_ms || 0;
				row.error = event.error || "";
				matched = true;
				break;
			}
		}
		if (!matched) {
			desk_assistant._stream_tools.push({
				id: event.id || "tool_" + desk_assistant._stream_tools.length,
				tool: event.tool || "tool",
				label: event.label || event.tool || "tool",
				args: event.args || {},
				summary: event.summary || "",
				duration_ms: event.duration_ms || 0,
				error: event.error || "",
				running: false,
			});
		}
		const still_running = desk_assistant._stream_tools.some(function (r) {
			return r.running;
		});
		desk_assistant.render_tool_drawer(desk_assistant._$stream, desk_assistant._stream_tools, {
			running: still_running,
		});
		desk_assistant.scroll_messages();
		return;
	}
	if (event.type === "status") {
		if (desk_assistant._stream_tools && desk_assistant._stream_tools.length) {
			return;
		}
		desk_assistant.reset_typewriter();
		if (!desk_assistant._$stream) {
			desk_assistant.begin_stream_bubble();
		}
		desk_assistant._stream_text = "";
		desk_assistant._$stream.find(".desk-assistant-stream-body").empty();
		desk_assistant._$stream
			.find(".desk-assistant-status")
			.text(event.text || "")
			.show();
		desk_assistant.scroll_messages();
		return;
	}
	if (event.type === "delta") {
		if (!desk_assistant._$stream) {
			desk_assistant.begin_stream_bubble();
		}
		desk_assistant.enqueue_type(event.text || "");
		return;
	}
	if (event.type === "done") {
		desk_assistant.merge_citations(event.citations);
		desk_assistant._pending_finish = {
			text: event.message || desk_assistant._stream_text || "",
			session: event.session,
			provider: event.provider,
			model: event.model,
			tools: event.tools || desk_assistant._stream_tools || [],
		};
		desk_assistant.pump_type();
		return;
	}
	if (event.type === "error") {
		desk_assistant.reset_typewriter();
		desk_assistant.finish_stream_bubble(
			event.message || __("Could not send. Check your key in User AI Settings."),
			{ is_error: true, tools: desk_assistant._stream_tools || [] }
		);
	}
};

desk_assistant.render_image_previews = function () {
	const $bar = $("#da-image-previews");
	if (!$bar.length) {
		return;
	}
	const list = desk_assistant._pending_images || [];
	$bar.empty();
	if (!list.length) {
		$bar.attr("hidden", true);
		return;
	}
	$bar.removeAttr("hidden");
	list.forEach(function (img, idx) {
		const $chip = $('<div class="da-img-chip">');
		$("<img>")
			.attr("src", img.preview_url)
			.attr("alt", img.name || __("Image"))
			.attr("title", img.name || "")
			.appendTo($chip);
		$('<button type="button" class="da-img-remove">')
			.html(desk_assistant.ICONS.close)
			.attr("title", __("Remove image"))
			.attr("aria-label", __("Remove image"))
			.on("click", function (e) {
				e.preventDefault();
				desk_assistant._pending_images.splice(idx, 1);
				desk_assistant.render_image_previews();
			})
			.appendTo($chip);
		$bar.append($chip);
	});
};

desk_assistant.read_image_file = function (file) {
	return new Promise(function (resolve, reject) {
		const allowed = ["image/png", "image/jpeg", "image/webp", "image/gif"];
		const mime = (file && file.type ? file.type : "").toLowerCase();
		if (allowed.indexOf(mime) === -1) {
			reject(new Error(__("Only PNG, JPEG, WEBP, and GIF images are supported.")));
			return;
		}
		const reader = new FileReader();
		reader.onerror = function () {
			reject(new Error(__("Could not read image file.")));
		};
		reader.onload = function () {
			const data_url = String(reader.result || "");
			if (mime === "image/gif") {
				const b64 = data_url.split(",")[1] || "";
				if (b64.length > 2.6 * 1024 * 1024) {
					reject(new Error(__("GIF image must be under 2 MB.")));
					return;
				}
				resolve({
					name: file.name || "image.gif",
					mime_type: "image/gif",
					data: b64,
					preview_url: data_url,
				});
				return;
			}
			const img = new Image();
			img.onerror = function () {
				reject(new Error(__("Invalid image file.")));
			};
			img.onload = function () {
				try {
					const max_dim = desk_assistant.MAX_IMAGE_DIM || 1600;
					let w = img.naturalWidth || img.width;
					let h = img.naturalHeight || img.height;
					if (w > max_dim || h > max_dim) {
						const scale = Math.min(max_dim / w, max_dim / h);
						w = Math.max(1, Math.round(w * scale));
						h = Math.max(1, Math.round(h * scale));
					}
					const canvas = document.createElement("canvas");
					canvas.width = w;
					canvas.height = h;
					const ctx = canvas.getContext("2d");
					ctx.drawImage(img, 0, 0, w, h);
					const out_mime = mime === "image/png" && file.size < 600 * 1024 ? "image/png" : "image/jpeg";
					const out_url = canvas.toDataURL(out_mime, 0.86);
					const b64 = out_url.split(",")[1] || "";
					resolve({
						name: file.name || "screenshot.jpg",
						mime_type: out_mime,
						data: b64,
						preview_url: out_url,
					});
				} catch (err) {
					reject(err);
				}
			};
			img.src = data_url;
		};
		reader.readAsDataURL(file);
	});
};

desk_assistant.add_image_files = function (file_list) {
	const files = Array.prototype.slice.call(file_list || []).filter(function (f) {
		return f && f.type && f.type.indexOf("image/") === 0;
	});
	if (!files.length) {
		return;
	}
	const slots = Math.max(0, desk_assistant.MAX_IMAGES - (desk_assistant._pending_images || []).length);
	if (!slots) {
		frappe.show_alert({
			message: __("You can attach up to {0} images per message.", [desk_assistant.MAX_IMAGES]),
			indicator: "orange",
		});
		return;
	}
	files.slice(0, slots).forEach(function (file) {
		desk_assistant
			.read_image_file(file)
			.then(function (item) {
				if ((desk_assistant._pending_images || []).length < desk_assistant.MAX_IMAGES) {
					desk_assistant._pending_images.push(item);
					desk_assistant.render_image_previews();
				}
			})
			.catch(function (err) {
				frappe.show_alert({
					message: (err && err.message) || __("Could not attach image."),
					indicator: "orange",
				});
			});
	});
};

desk_assistant.send = function () {
	if (desk_assistant._busy) {
		return;
	}
	const $input = $("#desk-assistant-input");
	const text = ($input.val() || "").trim();
	const images = (desk_assistant._pending_images || []).slice();
	if (!text && !images.length) {
		return;
	}
	$input.val("");
	if ($input[0]) {
		$input[0].style.height = "auto";
	}
	desk_assistant._pending_images = [];
	desk_assistant.render_image_previews();
	desk_assistant._user_scrolled_up = false;
	desk_assistant._$active_user = desk_assistant.append_bubble("user", text, { images: images });
	const opts = images.length ? { images: images } : {};
	if (window.fetch) {
		desk_assistant.send_stream(text, opts);
	} else {
		desk_assistant.send_full(text, opts);
	}
};

desk_assistant.sync_user_image_urls = function ($el, refs) {
	if (!$el || !$el.length || !Array.isArray(refs) || !refs.length) {
		return;
	}
	const current = ($el.data("da-images") || []).slice();
	const merged = refs.map(function (ref, i) {
		const prev = current[i] || {};
		return {
			name: ref.name || prev.name || "image",
			mime_type: ref.mime_type || prev.mime_type || "image/png",
			file_url: ref.file_url || prev.file_url || "",
			preview_url: prev.preview_url || ref.file_url || "",
			data: prev.data || "",
		};
	});
	$el.data("da-images", merged);
};

desk_assistant.serialize_images_payload = function (images) {
	if (!images || !images.length) {
		return "";
	}
	return JSON.stringify(
		images.map(function (img) {
			if (img.file_url) {
				return {
					name: img.name || "image",
					mime_type: img.mime_type || "image/png",
					file_url: img.file_url,
				};
			}
			return {
				name: img.name || "image",
				mime_type: img.mime_type || "image/png",
				data: img.data || "",
			};
		})
	);
};

desk_assistant.send_full = function (text, opts) {
	const retry = !!(opts && opts.retry);
	const from_idx = (opts && opts.from_idx) || 0;
	const images_json = desk_assistant.serialize_images_payload(opts && opts.images);
	desk_assistant.set_busy(true);
	frappe.call({
		method: "desk_assistant.api.chat.send",
		args: {
			message: text,
			session: desk_assistant.session || "",
			context: JSON.stringify(desk_assistant.get_context()),
			retry: retry ? 1 : 0,
			from_idx: from_idx,
			images: images_json,
		},
		callback: function (r) {
			const msg = (r.message && r.message.message) || __("No reply from the model.");
			if (r.message && r.message.session) {
				desk_assistant.session = r.message.session;
			}
			if (
				r.message &&
				desk_assistant._$active_user &&
				desk_assistant._$active_user.length
			) {
				if (r.message.user_idx) {
					desk_assistant._$active_user.attr("data-idx", r.message.user_idx);
				}
				if (Array.isArray(r.message.user_images) && r.message.user_images.length) {
					desk_assistant.sync_user_image_urls(desk_assistant._$active_user, r.message.user_images);
				}
			}
			desk_assistant.merge_citations(r.message && r.message.citations);
			desk_assistant.append_bubble("assistant", msg, {
				prompt: text,
				tools: (r.message && r.message.tools) || [],
			});
			if (r.message && (r.message.provider || r.message.model)) {
				frappe.boot.desk_assistant = Object.assign({}, desk_assistant.boot(), {
					provider: r.message.provider || desk_assistant.boot().provider,
					model: r.message.model || desk_assistant.boot().model,
					has_api_key: true,
				});
				desk_assistant.refresh_header();
			}
			desk_assistant.set_busy(false);
			$("#desk-assistant-input").trigger("focus");
		},
		error: function (r) {
			desk_assistant.append_bubble("assistant", desk_assistant.error_text(r), {
				prompt: text,
				is_error: true,
			});
			desk_assistant.set_busy(false);
		},
	});
};

desk_assistant.send_stream = function (text, opts) {
	const retry = !!(opts && opts.retry);
	const from_idx = (opts && opts.from_idx) || 0;
	const images = (opts && opts.images) || [];
	const images_json = desk_assistant.serialize_images_payload(images);
	desk_assistant.set_busy(true);
	desk_assistant.begin_stream_bubble(text);
	const controller = new AbortController();
	desk_assistant._abort = controller;
	let fallback = false;
	const body = new URLSearchParams();
	body.set("message", text);
	body.set("session", desk_assistant.session || "");
	body.set("context", JSON.stringify(desk_assistant.get_context()));
	if (images_json) {
		body.set("images", images_json);
	}
	if (from_idx > 0) {
		body.set("from_idx", String(from_idx));
	} else if (retry) {
		body.set("retry", "1");
	}
	fetch("/api/method/desk_assistant.api.chat.stream", {
		method: "POST",
		credentials: "same-origin",
		signal: controller.signal,
		headers: {
			Accept: "application/x-ndjson",
			"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
			"X-Frappe-CSRF-Token": frappe.csrf_token || "",
			"X-Requested-With": "XMLHttpRequest",
		},
		body: body.toString(),
	})
		.then(function (res) {
			const ctype = (res.headers.get("content-type") || "").toLowerCase();
			if (res.ok && ctype.indexOf("ndjson") !== -1) {
				return desk_assistant.read_ndjson(res);
			}
			return res.text().then(function (raw) {
				if (!res.ok && res.status !== 404) {
					const parsed = desk_assistant.error_text({
						responseJSON: desk_assistant.parse_json_silent(raw),
						message: raw,
					});
					throw new Error(parsed);
				}
				const err = new Error("stream-fallback");
				err._fallback = true;
				throw err;
			});
		})
		.catch(function (err) {
			if (err && err.name === "AbortError") {
				desk_assistant.flush_typewriter();
				desk_assistant.finish_stream_bubble(desk_assistant._stream_text || __("Stopped."), {
					prompt: text,
					is_error: !desk_assistant._stream_text,
				});
				return;
			}
			if (err && err._fallback) {
				fallback = true;
				desk_assistant.send_full(text, { retry: retry, from_idx: from_idx, images: images });
				return;
			}
			const msg =
				(err && err.message) || __("Could not send. Check your key in User AI Settings.");
			desk_assistant.reset_typewriter();
			if (desk_assistant._$stream) {
				desk_assistant.finish_stream_bubble(msg, { prompt: text, is_error: true });
			} else {
				desk_assistant.append_bubble("assistant", msg, { prompt: text, is_error: true });
			}
		})
		.finally(function () {
			desk_assistant._abort = null;
			if (fallback) {
				return;
			}
			if (desk_assistant._type_queue || desk_assistant._pending_finish) {
				desk_assistant.pump_type();
				return;
			}
			if (desk_assistant._$stream) {
				const partial = (desk_assistant._stream_text || "").trim();
				desk_assistant.finish_stream_bubble(
					partial || __("Connection closed before the reply finished."),
					{ prompt: text, is_error: !partial }
				);
			}
			desk_assistant.end_busy();
		});
};

desk_assistant.read_ndjson = function (res) {
	const reader = res.body && res.body.getReader ? res.body.getReader() : null;
	if (!reader) {
		return res.text().then(function (raw) {
			desk_assistant.consume_ndjson_chunk(raw, true);
		});
	}
	const decoder = new TextDecoder();
	let buf = "";
	const pump = function () {
		return reader.read().then(function (result) {
			if (result.value) {
				buf += decoder.decode(result.value, { stream: !result.done });
			}
			buf = desk_assistant.consume_ndjson_chunk(buf, !!result.done);
			if (!result.done) {
				return pump();
			}
		});
	};
	return pump();
};

desk_assistant.consume_ndjson_chunk = function (buf, flush) {
	const parts = String(buf || "").split("\n");
	const rest = flush ? "" : parts.pop();
	if (flush && parts.length && parts[parts.length - 1] === "") {
		parts.pop();
	}
	parts.forEach(function (line) {
		const trimmed = line.trim();
		if (!trimmed) {
			return;
		}
		try {
			desk_assistant.apply_stream_event(JSON.parse(trimmed));
		} catch (e) {
			console.error(e);
		}
	});
	return rest || "";
};

desk_assistant.session_from_route = function () {
	const route = (frappe.get_route && frappe.get_route()) || [];
	if (route[0] === "Form" && route[1] === "AI Chat Session" && route[2]) {
		return route[2];
	}
	return "";
};

desk_assistant.render_load_more = function () {
	const $box = $("#desk-assistant-messages");
	$box.find(".da-load-more-wrap").remove();
	if (!desk_assistant._has_more || !desk_assistant._oldest_idx || !desk_assistant.session) {
		return;
	}
	const $wrap = $('<div class="da-load-more-wrap">');
	$('<button type="button" class="btn btn-default btn-xs da-load-more">')
		.text(__("Load earlier messages"))
		.on("click", function () {
			desk_assistant.load_earlier_messages();
		})
		.appendTo($wrap);
	$box.prepend($wrap);
};

desk_assistant.load_earlier_messages = function () {
	if (!desk_assistant.session || !desk_assistant._oldest_idx || desk_assistant._loading_more) {
		return;
	}
	desk_assistant._loading_more = true;
	const box = document.getElementById("desk-assistant-messages");
	const prev_height = box ? box.scrollHeight : 0;
	frappe.call({
		method: "desk_assistant.api.chat.get_session_messages",
		args: {
			session: desk_assistant.session,
			before_idx: desk_assistant._oldest_idx,
		},
		callback: function (r) {
			const data = r.message || {};
			desk_assistant._has_more = !!data.has_more;
			if (data.oldest_idx != null) {
				desk_assistant._oldest_idx = data.oldest_idx;
			}
			desk_assistant.merge_citations(data.citations);
			const $box = $("#desk-assistant-messages");
			$box.find(".da-load-more-wrap").remove();
			const rows = data.messages || [];
			const frag = document.createDocumentFragment();
			rows.forEach(function (row) {
				const $el = $("<div>").addClass("desk-assistant-bubble " + row.role);
				if (row.role === "assistant") {
					desk_assistant.paint_assistant($el, row.content || "", { tools: row.tools || [] });
				} else {
					desk_assistant.paint_user($el, row.content || "", {
						idx: row.idx,
						images: row.images || [],
					});
				}
				frag.appendChild($el[0]);
			});
			$box.prepend(frag);
			desk_assistant.render_load_more();
			desk_assistant.schedule_charts(true);
			if (box) {
				box.scrollTop = Math.max(0, box.scrollHeight - prev_height);
			}
		},
		always: function () {
			desk_assistant._loading_more = false;
		},
	});
};

desk_assistant.apply_session = function (data) {
	const payload = data || {};
	desk_assistant.session = payload.session || null;
	desk_assistant.session_title = payload.title || "";
	desk_assistant._has_more = !!payload.has_more;
	desk_assistant._oldest_idx = payload.oldest_idx || null;
	desk_assistant._doc_links = {};
	desk_assistant.merge_citations(payload.citations);
	const rows = payload.messages || [];
	if (!rows.length) {
		$("#desk-assistant-messages").html(desk_assistant.empty_state_html());
		desk_assistant.update_context();
		return;
	}
	$("#desk-assistant-messages").empty();
	desk_assistant.render_load_more();
	rows.forEach(function (row) {
		desk_assistant.append_bubble(row.role, row.content || "", {
			idx: row.idx,
			tools: row.tools || [],
			images: row.images || [],
		});
	});
	desk_assistant.schedule_charts(true);
	desk_assistant.schedule_scroll(true);
	desk_assistant.update_context();
};

desk_assistant.open_session = function (session_name) {
	const name = (session_name || "").trim();
	if (!name) {
		desk_assistant.open();
		return;
	}
	desk_assistant.open();
	desk_assistant.hide_settings(true);
	desk_assistant.hide_history(true);
	desk_assistant.stop();
	frappe.call({
		method: "desk_assistant.api.chat.resume_session",
		args: { session: name },
		callback: function (r) {
			desk_assistant.apply_session(r.message || {});
		},
	});
};

desk_assistant.restore_session = function () {
	const named = desk_assistant.session_from_route();
	frappe.call({
		method: named
			? "desk_assistant.api.chat.resume_session"
			: "desk_assistant.api.chat.get_open_session",
		args: named ? { session: named } : {},
		callback: function (r) {
			desk_assistant.apply_session(r.message || {});
		},
	});
};

desk_assistant.start_new_chat = function () {
	desk_assistant.stop();
	desk_assistant.hide_settings(true);
	desk_assistant.hide_history(true);
	frappe.call({
		method: "desk_assistant.api.chat.new_session",
		callback: function (r) {
			desk_assistant.apply_session(r.message || {});
		},
	});
};

desk_assistant.toggle_history = function () {
	if ($("#desk-assistant-panel").hasClass("is-history")) {
		desk_assistant.hide_history();
		return;
	}
	desk_assistant.show_history();
};

desk_assistant.show_history = function () {
	desk_assistant.hide_settings(true);
	const $panel = $("#desk-assistant-panel");
	$panel.addClass("is-history");
	$panel.find(".da-history").attr("title", __("Back to chat")).attr("aria-pressed", "true");
	$("#desk-assistant-history").removeAttr("hidden");
	$("#desk-assistant-context").removeClass("is-visible").empty();
	desk_assistant.load_history_list();
};

desk_assistant.hide_history = function (quiet) {
	const $panel = $("#desk-assistant-panel");
	if (!$panel.hasClass("is-history")) {
		return;
	}
	$panel.removeClass("is-history");
	$panel.find(".da-history").attr("title", __("Chat history")).attr("aria-pressed", "false");
	$("#desk-assistant-history").attr("hidden", true);
	if (!quiet) {
		desk_assistant.update_context();
	}
};

desk_assistant.format_history_when = function (raw) {
	if (!raw) {
		return "";
	}
	if (window.frappe && frappe.datetime && typeof frappe.datetime.comment_when === "function") {
		try {
			const rendered = frappe.datetime.comment_when(raw);
			const text = String(rendered || "")
				.replace(/<[^>]+>/g, " ")
				.replace(/\s+/g, " ")
				.trim();
			if (text) {
				return text;
			}
		} catch (e) {
			// fallback below
		}
	}
	return String(raw).slice(0, 16);
};

desk_assistant.load_history_list = function () {
	const $list = $("#da-history-list");
	if (!$list.length) {
		return;
	}
	$list.html('<div class="da-history-empty">' + desk_assistant.escape_html(__("Loading chats…")) + "</div>");
	frappe.call({
		method: "desk_assistant.api.chat.list_sessions",
		args: { limit: 30 },
		callback: function (r) {
			desk_assistant.render_history_list(r.message || []);
		},
		error: function () {
			$list.html(
				'<div class="da-history-empty">' +
				desk_assistant.escape_html(__("Could not load chat history.")) +
				"</div>"
			);
		},
	});
};

desk_assistant.render_history_list = function (rows) {
	const $list = $("#da-history-list");
	if (!$list.length) {
		return;
	}
	$list.empty();
	if (!rows || !rows.length) {
		$list.append(
			$('<div class="da-history-empty">').text(__("No chats yet. Start a conversation!"))
		);
		return;
	}
	rows.forEach(function (row) {
		const is_current = row.name && row.name === desk_assistant.session;
		const $item = $('<div class="da-history-item">').toggleClass("is-active", !!is_current);
		const $main = $('<button type="button" class="da-history-main">')
			.on("click", function () {
				desk_assistant.open_session(row.name);
			});
		$main.append(
			$('<div class="da-history-title">')
				.text(row.title || __("Chat"))
				.attr("title", row.title || __("Chat"))
		);
		const meta_parts = [];
		const when = desk_assistant.format_history_when(row.modified);
		if (when) {
			meta_parts.push(when);
		}
		const count = parseInt(row.message_count || 0, 10) || 0;
		meta_parts.push(count === 1 ? __("1 message") : __("{0} messages", [String(count)]));
		$main.append($('<div class="da-history-meta">').text(meta_parts.join(" · ")));

		const $acts = $('<div class="da-history-actions">');
		$('<button type="button" class="da-icon-btn da-history-rename">')
			.html(desk_assistant.ICONS.edit)
			.attr("title", __("Rename chat"))
			.attr("aria-label", __("Rename chat"))
			.on("click", function (e) {
				e.preventDefault();
				e.stopPropagation();
				desk_assistant.prompt_rename_session(row);
			})
			.appendTo($acts);
		$('<button type="button" class="da-icon-btn da-history-delete">')
			.html(desk_assistant.ICONS.trash)
			.attr("title", __("Delete chat"))
			.attr("aria-label", __("Delete chat"))
			.on("click", function (e) {
				e.preventDefault();
				e.stopPropagation();
				desk_assistant.confirm_delete_session(row);
			})
			.appendTo($acts);

		$item.append($main).append($acts);
		$list.append($item);
	});
};

desk_assistant.prompt_rename_session = function (row) {
	if (!row || !row.name) {
		return;
	}
	frappe.prompt(
		[
			{
				fieldname: "title",
				label: __("Chat Title"),
				fieldtype: "Data",
				reqd: 1,
				default: row.title || "",
			},
		],
		function (values) {
			const next_title = (values && values.title ? String(values.title) : "").trim();
			if (!next_title) {
				return;
			}
			frappe.call({
				method: "desk_assistant.api.chat.rename_session",
				args: { session: row.name, title: next_title },
				callback: function (r) {
					const updated = (r.message && r.message.title) || next_title;
					if (desk_assistant.session === row.name) {
						desk_assistant.session_title = updated;
					}
					desk_assistant.load_history_list();
				},
			});
		},
		__("Rename Chat"),
		__("Save")
	);
};

desk_assistant.confirm_delete_session = function (row) {
	if (!row || !row.name) {
		return;
	}
	const title = row.title || row.name;
	frappe.confirm(
		__("Delete chat \"{0}\" and its attachments?", [desk_assistant.escape_html(title)]),
		function () {
			frappe.call({
				method: "desk_assistant.api.chat.delete_session",
				args: { session: row.name },
				callback: function () {
					if (desk_assistant.session === row.name) {
						desk_assistant.apply_session({});
					}
					desk_assistant.load_history_list();
					frappe.show_alert({ message: __("Chat deleted."), indicator: "green" });
				},
			});
		}
	);
};

desk_assistant.toggle_settings = function () {
	if ($("#desk-assistant-panel").hasClass("is-settings")) {
		desk_assistant.hide_settings();
		return;
	}
	desk_assistant.show_settings();
};

desk_assistant.show_settings = function () {
	desk_assistant.hide_history(true);
	const $panel = $("#desk-assistant-panel");
	$panel.addClass("is-settings");
	$panel.find(".da-settings").attr("title", __("Back to chat")).attr("aria-pressed", "true");
	$("#desk-assistant-settings").removeAttr("hidden");
	$("#desk-assistant-context").removeClass("is-visible").empty();
	desk_assistant.fill_panel_settings();
};

desk_assistant.hide_settings = function (quiet) {
	const $panel = $("#desk-assistant-panel");
	if (!$panel.hasClass("is-settings")) {
		return;
	}
	$panel.removeClass("is-settings");
	$panel.find(".da-settings").attr("title", __("Your AI settings")).attr("aria-pressed", "false");
	$("#desk-assistant-settings").attr("hidden", true);
	if (!quiet) {
		desk_assistant.update_context();
		desk_assistant.refresh_status();
	}
};

desk_assistant.fill_panel_settings = function () {
	const $provider = $("#da-set-provider");
	if (!$provider.find("option").length) {
		$provider.append($("<option>").val("").text(__("Site default")));
		(desk_assistant.PROVIDERS || []).forEach(function (id) {
			$provider.append($("<option>").val(id).text(id));
		});
	}
	frappe.call({
		method: "desk_assistant.api.sidebar.get_llm_settings",
		callback: function (r) {
			desk_assistant.apply_panel_payload(r.message || {});
		},
	});
};

desk_assistant.apply_panel_payload = function (msg) {
	desk_assistant._panel_defaults = msg;
	desk_assistant.fill_profile_select(msg);
	const active = (msg.profiles || []).filter(function (row) {
		return row.is_active;
	})[0];
	const selected = $("#da-set-profile").val();
	let row = null;
	if (selected && selected !== "__new__") {
		row = (msg.profiles || []).filter(function (item) {
			return item.name === selected;
		})[0];
	}
	if (!row) {
		row = active || null;
	}
	desk_assistant.apply_profile_fields(row, msg);
	desk_assistant.apply_status({
		provider: msg.active_provider || "",
		model: msg.active_model || "",
		has_api_key: msg.active_has_api_key != null ? msg.active_has_api_key : msg.has_api_key,
	});
	desk_assistant.fetch_panel_models(true);
};

desk_assistant.fill_profile_select = function (msg) {
	const $sel = $("#da-set-profile").empty();
	const profiles = msg.profiles || [];
	const site_active = !msg.profile;
	$sel.append(
		$("<option>")
			.val("")
			.text(site_active ? __("Site default (Active)") : __("Site default"))
	);
	profiles.forEach(function (row) {
		const mark = row.is_active ? " (" + __("Active") + ")" : "";
		$sel.append($("<option>").val(row.name).text((row.label || row.model || row.provider) + mark));
	});
	$sel.append($("<option>").val("__new__").text(__("New provider…")));
	const current = msg.profile || "";
	$sel.val(current);
};

desk_assistant.apply_profile_fields = function (row, msg) {
	const provider = (row && row.provider) || (msg && msg.provider) || "";
	const model = (row && row.model) || (msg && msg.model) || "";
	const url = (row && row.base_url) || (msg && msg.base_url) || "";
	const has_key = row ? !!row.has_api_key : !!(msg && msg.has_api_key);
	$("#da-set-provider").val(provider);
	$("#da-set-model").val(model);
	if (!provider && msg && msg.active_provider && msg.active_model) {
		$("#da-set-model").attr(
			"placeholder",
			__("Site default ({0} · {1})", [msg.active_provider, msg.active_model])
		);
	} else {
		$("#da-set-model").attr("placeholder", __("e.g. gpt-4o-mini"));
	}
	$("#da-set-url").val(url);
	$("#da-set-key").val("");
	$("#da-set-key").attr(
		"placeholder",
		has_key ? __("Saved — leave blank to keep") : __("Paste your API key")
	);
	if (!url && provider && desk_assistant.form && desk_assistant.form.DEFAULTS[provider]) {
		$("#da-set-url").val(desk_assistant.form.DEFAULTS[provider]);
	}
};

desk_assistant.current_profile_name = function () {
	const val = $("#da-set-profile").val() || "";
	if (!val || val === "__new__") {
		return "";
	}
	return val;
};

desk_assistant.start_new_profile = function () {
	$("#da-set-profile").val("__new__");
	$("#da-set-model").val("");
	$("#da-set-key").val("");
	$("#da-set-key").attr("placeholder", __("Paste your API key"));
	const provider = $("#da-set-provider").val() || "openai";
	$("#da-set-provider").val(provider);
	desk_assistant.apply_panel_provider(true);
};

desk_assistant.on_profile_change = function () {
	const name = $("#da-set-profile").val();
	if (name === "__new__") {
		desk_assistant.start_new_profile();
		return;
	}
	if (!name) {
		frappe.call({
			method: "desk_assistant.api.sidebar.save_llm_settings",
			args: { provider: "", llm_model: "", base_url: "" },
			freeze: true,
			freeze_message: __("Switching to site default…"),
			callback: function (r) {
				desk_assistant.apply_panel_payload(r.message || {});
				desk_assistant.reload_open_settings_form();
				frappe.show_alert({ message: __("Switched to site default provider."), indicator: "green" });
			},
		});
		return;
	}
	frappe.call({
		method: "desk_assistant.api.sidebar.activate_profile",
		args: { profile: name },
		freeze: true,
		freeze_message: __("Switching provider…"),
		callback: function (r) {
			desk_assistant.apply_panel_payload(r.message || {});
			desk_assistant.reload_open_settings_form();
		},
	});
};

desk_assistant.delete_panel_profile = function () {
	const name = desk_assistant.current_profile_name();
	if (!name) {
		frappe.show_alert({ message: __("Save this provider first."), indicator: "orange" });
		return;
	}
	frappe.call({
		method: "desk_assistant.api.sidebar.delete_profile",
		args: { profile: name },
		freeze: true,
		callback: function (r) {
			desk_assistant.apply_panel_payload(r.message || {});
			desk_assistant.reload_open_settings_form();
			frappe.show_alert({ message: __("Removed saved provider."), indicator: "green" });
		},
	});
};

desk_assistant.apply_panel_provider = function (reset_model) {
	const provider = $("#da-set-provider").val() || "";
	$("#da-set-models").empty();
	if (!provider) {
		if (reset_model) {
			$("#da-set-model").val("");
			$("#da-set-url").val("");
		}
		return;
	}
	if (reset_model) {
		const default_model =
			(desk_assistant._panel_defaults &&
				desk_assistant._panel_defaults.models &&
				desk_assistant._panel_defaults.models[provider]) ||
			"";
		$("#da-set-model").val(default_model);
	}
	const defaults = (desk_assistant.form && desk_assistant.form.DEFAULTS) || {};
	const fixed = defaults[provider];
	if (!fixed) {
		return;
	}
	const current = ($("#da-set-url").val() || "").replace(/\/$/, "");
	const known = Object.values(defaults)
		.concat(["http://localhost:11434/v1", "https://generativelanguage.googleapis.com/v1beta/openai"])
		.map(function (u) {
			return (u || "").replace(/\/$/, "");
		});
	if (!current || known.includes(current)) {
		$("#da-set-url").val(fixed);
	}
};

desk_assistant.panel_key = function () {
	const raw = $("#da-set-key").val() || "";
	if (desk_assistant.form && desk_assistant.form.is_dummy_key(raw)) {
		return "";
	}
	return raw;
};

desk_assistant.fetch_panel_models = function (quiet) {
	const provider = $("#da-set-provider").val();
	if (!provider) {
		return;
	}
	frappe.call({
		method: "desk_assistant.api.models.list_models",
		args: {
			provider: provider,
			base_url: $("#da-set-url").val() || "",
			api_key: desk_assistant.panel_key(),
			source: "user",
			settings_doctype: "User AI Settings",
			settings_name: frappe.session.user,
			settings_user: frappe.session.user,
			profile_name: desk_assistant.current_profile_name(),
		},
		freeze: !quiet,
		freeze_message: __("Loading models…"),
		callback: function (r) {
			const msg = r.message || {};
			if (!msg.ok) {
				if (!quiet && msg.message) {
					frappe.show_alert({ message: msg.message, indicator: "orange" });
				}
				return;
			}
			const $list = $("#da-set-models").empty();
			(msg.models || []).forEach(function (id) {
				$list.append($("<option>").attr("value", id));
			});
			if (!quiet) {
				frappe.show_alert({
					message: __("Loaded {0} models. Click Model and type to pick one.", [
						cstr((msg.models || []).length),
					]),
					indicator: "green",
				});
			}
		},
	});
};

desk_assistant.sync_header_from_panel = function () {
	desk_assistant.apply_status({
		provider: $("#da-set-provider").val() || desk_assistant.boot().provider || "",
		model: $("#da-set-model").val() || desk_assistant.boot().model || "",
	});
};

desk_assistant.save_panel_settings = function () {
	const provider = $("#da-set-provider").val() || "";
	const model = $("#da-set-model").val() || "";
	const is_new = $("#da-set-profile").val() === "__new__";
	frappe.call({
		method: "desk_assistant.api.sidebar.save_llm_settings",
		args: {
			provider: provider,
			llm_model: model,
			model: model,
			base_url: $("#da-set-url").val() || "",
			api_key: desk_assistant.panel_key(),
			profile: is_new ? "" : desk_assistant.current_profile_name(),
			as_new: is_new ? 1 : 0,
		},
		freeze: true,
		freeze_message: __("Saving…"),
		callback: function (r) {
			desk_assistant.apply_panel_payload(r.message || {});
			desk_assistant.reload_open_settings_form();
			$("#da-set-key").val("");
			frappe.show_alert({ message: __("Settings saved."), indicator: "green" });
		},
	});
};

desk_assistant.test_panel_settings = function () {
	frappe.call({
		method: "desk_assistant.api.chat.test_connection",
		args: {
			settings_user: frappe.session.user,
			profile: desk_assistant.current_profile_name(),
		},
		freeze: true,
		freeze_message: __("Calling the model…"),
		callback: function (r) {
			const msg = r.message || {};
			const who = [msg.provider, msg.model].filter(Boolean).join(" · ");
			const reply = msg.reply || __("Connected.");
			frappe.show_alert({
				message: who ? `${who}: ${reply}` : reply,
				indicator: "green",
			});
		},
	});
};

desk_assistant.bind = function () {
	const $panel = $("#desk-assistant-panel");

	$panel.find(".da-collapse").on("click", function () {
		desk_assistant.apply_layout(desk_assistant.clamp_width(desk_assistant.current_width()), true);
	});
	$("#desk-assistant-tab").on("click", function () {
		desk_assistant.apply_layout(desk_assistant.clamp_width(desk_assistant.current_width()), false);
	});
	$panel.find(".da-wide").on("click", function () {
		const wide = Math.floor(window.innerWidth * 0.5);
		const current = desk_assistant.current_width();
		if (current >= wide - 12) {
			const restore = desk_assistant._narrow_width || desk_assistant.DEFAULT_WIDTH;
			desk_assistant._narrow_width = null;
			desk_assistant.apply_layout(restore, false);
			$panel.find(".da-wide").attr("title", __("Wide")).attr("aria-pressed", "false");
			return;
		}
		desk_assistant._narrow_width = current;
		desk_assistant.apply_layout(wide, false);
		$panel.find(".da-wide").attr("title", __("Normal width")).attr("aria-pressed", "true");
	});
	$panel.find(".da-help").on("click", function () {
		desk_assistant.show_tutorial(true);
	});
	$panel.find(".da-settings").on("click", function () {
		desk_assistant.toggle_settings();
	});
	$panel.find("#da-set-profile").on("change", function () {
		desk_assistant.on_profile_change();
	});
	$panel.find(".da-add-profile").on("click", function () {
		desk_assistant.start_new_profile();
	});
	$panel.find(".da-del-profile").on("click", function () {
		desk_assistant.delete_panel_profile();
	});
	$panel.find("#da-set-provider").on("change", function () {
		desk_assistant.apply_panel_provider(true);
		desk_assistant.fetch_panel_models(false);
	});
	$panel.find(".da-fetch-models").on("click", function () {
		desk_assistant.fetch_panel_models(false);
	});
	$panel.find(".da-save-settings").on("click", function () {
		desk_assistant.save_panel_settings();
	});
	$panel.find(".da-test-settings").on("click", function () {
		desk_assistant.test_panel_settings();
	});
	$panel.find(".da-clear, .da-history-new").on("click", function () {
		desk_assistant.start_new_chat();
	});
	$panel.find(".da-history").on("click", function () {
		desk_assistant.toggle_history();
	});
	$("#da-scroll-bottom").on("click", function () {
		const box = document.getElementById("desk-assistant-messages");
		if (box) {
			desk_assistant._user_scrolled_up = false;
			if (typeof box.scrollTo === "function") {
				box.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
			} else {
				box.scrollTop = box.scrollHeight;
			}
			this.setAttribute("hidden", "");
		}
	});
	$panel.find(".da-stop").on("click", function () {
		desk_assistant.stop();
	});
	$panel.find(".da-send").on("click", function () {
		desk_assistant.send();
	});
	$panel.find(".da-attach-image").on("click", function () {
		if (!desk_assistant._busy) {
			$("#da-image-input").trigger("click");
		}
	});
	$("#da-image-input").on("change", function () {
		if (this.files && this.files.length) {
			desk_assistant.add_image_files(this.files);
		}
		this.value = "";
	});
	$("#desk-assistant-composer")
		.on("dragover dragenter", function (e) {
			e.preventDefault();
			e.stopPropagation();
			$(this).addClass("is-dragover");
		})
		.on("dragleave dragend", function (e) {
			e.preventDefault();
			e.stopPropagation();
			$(this).removeClass("is-dragover");
		})
		.on("drop", function (e) {
			e.preventDefault();
			e.stopPropagation();
			$(this).removeClass("is-dragover");
			const dt = e.originalEvent && e.originalEvent.dataTransfer;
			if (dt && dt.files && dt.files.length && !desk_assistant._busy) {
				desk_assistant.add_image_files(dt.files);
			}
		});
	$("#desk-assistant-input")
		.on("keydown", function (e) {
			if (e.key === "Enter" && !e.shiftKey) {
				e.preventDefault();
				desk_assistant.send();
			}
		})
		.on("paste", function (e) {
			const clip = e.originalEvent && e.originalEvent.clipboardData;
			if (!clip || !clip.items || desk_assistant._busy) {
				return;
			}
			const imgs = [];
			for (let i = 0; i < clip.items.length; i++) {
				const item = clip.items[i];
				if (item && item.kind === "file" && item.type && item.type.indexOf("image/") === 0) {
					const file = item.getAsFile();
					if (file) {
						imgs.push(file);
					}
				}
			}
			if (imgs.length) {
				e.preventDefault();
				desk_assistant.add_image_files(imgs);
			}
		})
		.on("input", function () {
			this.style.height = "auto";
			this.style.height = Math.min(150, Math.max(44, this.scrollHeight)) + "px";
		});

	desk_assistant.bind_resize($panel.find(".desk-assistant-handle"));

	$("#desk-assistant-messages")
		.on("scroll", function () {
			if (desk_assistant._scroll_raf) {
				return;
			}
			desk_assistant._scroll_raf = requestAnimationFrame(function () {
				desk_assistant._scroll_raf = null;
				desk_assistant.update_scroll_button();
			});
		})
		.on("click", ".da-code-copy", function (e) {
			e.preventDefault();
			e.stopPropagation();
			const $btn = $(this);
			const code = $btn.closest(".da-code-wrap").find("pre code").text() || "";
			frappe.utils.copy_to_clipboard(code);
			$btn.html(desk_assistant.ICONS.check).addClass("is-copied").attr("title", __("Copied"));
			clearTimeout($btn.data("da-copy-t"));
			$btn.data(
				"da-copy-t",
				setTimeout(function () {
					$btn.html(desk_assistant.ICONS.copy)
						.removeClass("is-copied")
						.attr("title", __("Copy code"));
				}, 1500)
			);
		})
		.on("click", ".da-starter-chip", function (e) {
			e.preventDefault();
			const prompt = $(this).attr("data-prompt") || $(this).text() || "";
			if (!prompt.trim() || desk_assistant._busy) {
				return;
			}
			$("#desk-assistant-input").val(prompt);
			desk_assistant.send();
		})
		.on("click", ".da-empty-setup", function (e) {
			e.preventDefault();
			desk_assistant.show_settings();
		})
		.on("click", "a[href^='/desk/'], a[href^='/app/']", function (e) {
			if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.which === 2) {
				return;
			}
			e.preventDefault();
			desk_assistant.open_desk_path(this.getAttribute("href") || "");
		});

	if (window.ResizeObserver && !desk_assistant._resize_observer) {
		const panel_el = document.getElementById("desk-assistant-panel");
		if (panel_el) {
			let last_w = panel_el.clientWidth;
			desk_assistant._resize_observer = new ResizeObserver(function () {
				const now_w = panel_el.clientWidth;
				if (now_w && Math.abs(now_w - last_w) > 12) {
					last_w = now_w;
					desk_assistant.schedule_charts(true);
				}
			});
			desk_assistant._resize_observer.observe(panel_el);
		}
	}

	if (frappe.router && frappe.router.on && !desk_assistant._router_bound) {
		desk_assistant._router_bound = true;
		frappe.router.on("change", function () {
			try {
				desk_assistant.update_context();
				if (desk_assistant.session_from_route()) {
					desk_assistant.restore_session();
				}
				const path = (window.location.pathname || "").toLowerCase();
				if (path.indexOf("desk-assistant") !== -1) {
					desk_assistant.open();
				}
			} catch (e) {
				console.error(e);
			}
		});
	}
};

desk_assistant.current_width = function () {
	const raw = getComputedStyle(document.documentElement).getPropertyValue("--desk-assistant-width");
	return parseInt(raw, 10) || desk_assistant.DEFAULT_WIDTH;
};

desk_assistant.bind_resize = function ($handle) {
	let start_x = 0;
	let start_w = 0;
	const on_move = function (e) {
		const dx = start_x - e.clientX;
		desk_assistant.apply_layout(start_w + dx, false);
	};
	const on_up = function () {
		$("body").removeClass("desk-assistant-resizing");
		$(document).off("mousemove.desk_assistant mouseup.desk_assistant");
		desk_assistant.schedule_charts(true);
	};
	$handle.on("mousedown", function (e) {
		e.preventDefault();
		start_x = e.clientX;
		start_w = desk_assistant.current_width();
		$("body").addClass("desk-assistant-resizing");
		$(document).on("mousemove.desk_assistant", on_move);
		$(document).on("mouseup.desk_assistant", on_up);
	});
};

desk_assistant.TUTORIAL_KEY = "desk_assistant_tutorial_seen_v1";

desk_assistant.mark_tutorial_seen = function () {
	try {
		localStorage.setItem(desk_assistant.TUTORIAL_KEY, "1");
	} catch (e) {
		// ignore storage errors
	}
};

desk_assistant.has_seen_tutorial = function () {
	try {
		return localStorage.getItem(desk_assistant.TUTORIAL_KEY) === "1";
	} catch (e) {
		return true;
	}
};

desk_assistant.open_user_settings = function () {
	const user = (frappe.session && frappe.session.user) || "";
	if (!user || !frappe.set_route) {
		return;
	}
	if (frappe.db && frappe.db.exists) {
		frappe.db.exists("User AI Settings", user).then(function (exists) {
			if (exists) {
				frappe.set_route("Form", "User AI Settings", user);
			} else {
				frappe.new_doc("User AI Settings", { user: user });
			}
		});
		return;
	}
	frappe.set_route("Form", "User AI Settings", user);
};

desk_assistant.tutorial_slides = function () {
	const esc = desk_assistant.escape_html;
	return [
		{
			badge: __("Overview"),
			title: __("Welcome to Desk Assistant"),
			body:
				'<p class="da-tut-lead">' +
				esc(
					__(
						"Ask questions about your ERP data right from the sidebar — invoices, stock, customers, reports, or the document you currently have open."
					)
				) +
				"</p>" +
				'<div class="da-tut-points">' +
				'<div class="da-tut-point">' +
				'<span class="da-tut-point-ico">' +
				desk_assistant.ICONS.shield +
				"</span>" +
				"<div><strong>" +
				esc(__("Read-only & permission-safe")) +
				"</strong><p>" +
				esc(
					__(
						"The assistant can only read records you can already view in Desk. It never modifies data or leaks API keys."
					)
				) +
				"</p></div></div>" +
				'<div class="da-tut-point">' +
				'<span class="da-tut-point-ico">' +
				desk_assistant.ICONS.chart +
				"</span>" +
				"<div><strong>" +
				esc(__("Tables, charts & clickable links")) +
				"</strong><p>" +
				esc(
					__(
						"Ask for a bar, line, pie, or donut chart to switch views inline, export SVG, or jump straight to cited records."
					)
				) +
				"</p></div></div>" +
				'<div class="da-tut-point">' +
				'<span class="da-tut-point-ico">' +
				desk_assistant.ICONS.layers +
				"</span>" +
				"<div><strong>" +
				esc(__("Works anywhere in Desk")) +
				"</strong><p>" +
				esc(
					__(
						"Open any document and ask about it directly, or collapse/resize the sidebar anytime."
					)
				) +
				"</p></div></div>" +
				"</div>",
		},
		{
			badge: __("Configuration"),
			title: __("AI Assistant Settings vs. User AI Settings"),
			body:
				'<p class="da-tut-lead">' +
				esc(
					__(
						"There are two settings DocTypes — one controlled site-wide by admins, and one personal to each user."
					)
				) +
				"</p>" +
				'<div class="da-tut-compare">' +
				'<div class="da-tut-card">' +
				'<div class="da-tut-card-tag is-site">' +
				esc(__("Site-Wide · Admin")) +
				"</div>" +
				"<h4>" +
				esc(__("AI Assistant Settings")) +
				"</h4>" +
				"<ul>" +
				"<li>" +
				esc(__("Master ON / OFF switch for the entire site")) +
				"</li>" +
				"<li>" +
				esc(__("Shared default provider, model & API key for all users")) +
				"</li>" +
				"<li>" +
				esc(__("Optional Allowed DocTypes, row/token limits & audit retention")) +
				"</li>" +
				"</ul>" +
				'<button type="button" class="btn btn-default btn-xs da-tut-open-site">' +
				esc(__("Open AI Assistant Settings")) +
				"</button>" +
				"</div>" +
				'<div class="da-tut-card">' +
				'<div class="da-tut-card-tag is-user">' +
				esc(__("Personal · Per User")) +
				"</div>" +
				"<h4>" +
				esc(__("User AI Settings")) +
				"</h4>" +
				"<ul>" +
				"<li>" +
				esc(__("Your own private API keys & saved providers (OpenAI, Claude, Groq…)")) +
				"</li>" +
				"<li>" +
				esc(__("Quick-switch saved models anytime via Settings in the sidebar")) +
				"</li>" +
				"<li>" +
				esc(__("Overrides the site default for your account only")) +
				"</li>" +
				"</ul>" +
				'<button type="button" class="btn btn-default btn-xs da-tut-open-user">' +
				esc(__("Open User AI Settings")) +
				"</button>" +
				"</div>" +
				"</div>" +
				'<div class="da-tut-callout"><strong>' +
				esc(__("Priority rule:")) +
				"</strong> " +
				esc(
					__(
						"Your active profile in User AI Settings is used first. Leave it on Site default to inherit the shared key from AI Assistant Settings."
					)
				) +
				"</div>",
		},
		{
			badge: __("Chat Tips"),
			title: __("Edit, Retry & Iterate Faster"),
			body:
				'<p class="da-tut-lead">' +
				esc(__("A few handy controls to get better answers faster:")) +
				"</p>" +
				'<div class="da-tut-points">' +
				'<div class="da-tut-point">' +
				'<span class="da-tut-point-ico">' +
				desk_assistant.ICONS.edit +
				"</span>" +
				"<div><strong>" +
				esc(__("Edit & Retry on your messages")) +
				"</strong><p>" +
				esc(
					__(
						"Use the icons below any message you sent to Copy, Retry, or Edit your prompt. Editing an older message refreshes everything below it."
					)
				) +
				"</p></div></div>" +
				'<div class="da-tut-point">' +
				'<span class="da-tut-point-ico">' +
				desk_assistant.ICONS.settings +
				"</span>" +
				"<div><strong>" +
				esc(__("Switch models from the sidebar")) +
				"</strong><p>" +
				esc(
					__(
						"Click the Settings icon in the sidebar header to add multiple providers, fetch available models, and test your connection without leaving your screen."
					)
				) +
				"</p></div></div>" +
				'<div class="da-tut-point">' +
				'<span class="da-tut-point-ico">' +
				desk_assistant.ICONS.help +
				"</span>" +
				"<div><strong>" +
				esc(__("Reopen this guide anytime")) +
				"</strong><p>" +
				esc(
					__(
						"Click the Help icon in the sidebar header or Quick Guide on either Settings form whenever you need a refresher."
					)
				) +
				"</p></div></div>" +
				"</div>",
		},
	];
};

desk_assistant.maybe_show_tutorial = function (allow_without_panel) {
	if (desk_assistant._tutorial_checked || desk_assistant.has_seen_tutorial()) {
		return;
	}
	desk_assistant._tutorial_checked = true;
	setTimeout(function () {
		if (
			!desk_assistant.has_seen_tutorial() &&
			(allow_without_panel || document.getElementById("desk-assistant-panel"))
		) {
			desk_assistant.show_tutorial(false);
		}
	}, 450);
};

desk_assistant.show_tutorial = function (force) {
	if (!(window.frappe && frappe.ui && frappe.ui.Dialog)) {
		return;
	}
	if (!force && desk_assistant.has_seen_tutorial()) {
		return;
	}
	const slides = desk_assistant.tutorial_slides();
	let step = 0;
	if (desk_assistant._tutorial_dialog) {
		try {
			desk_assistant._tutorial_dialog.hide();
		} catch (e) {
			// ignore
		}
	}
	const d = new frappe.ui.Dialog({
		title: __("Desk Assistant Quick Guide"),
		size: "large",
		fields: [{ fieldtype: "HTML", fieldname: "guide_html" }],
		onhide: function () {
			desk_assistant.mark_tutorial_seen();
			if (desk_assistant._tutorial_dialog === d) {
				desk_assistant._tutorial_dialog = null;
			}
		},
	});
	desk_assistant._tutorial_dialog = d;

	const render = function () {
		const slide = slides[step];
		const dots = slides
			.map(function (_s, idx) {
				return (
					'<button type="button" class="da-tut-dot' +
					(idx === step ? " is-active" : "") +
					'" data-step="' +
					idx +
					'" aria-label="' +
					desk_assistant.escape_html(__("Step {0}", [idx + 1])) +
					'"></button>'
				);
			})
			.join("");
		const html =
			'<div class="da-tut-wrap">' +
			'<div class="da-tut-top">' +
			'<span class="da-tut-badge">' +
			desk_assistant.escape_html(slide.badge) +
			"</span>" +
			'<span class="da-tut-step-count">' +
			(step + 1) +
			" / " +
			slides.length +
			"</span>" +
			"</div>" +
			'<h3 class="da-tut-title">' +
			desk_assistant.escape_html(slide.title) +
			"</h3>" +
			'<div class="da-tut-body">' +
			slide.body +
			"</div>" +
			'<div class="da-tut-footer">' +
			'<div class="da-tut-dots">' +
			dots +
			"</div>" +
			'<div class="da-tut-nav">' +
			(step > 0
				? '<button type="button" class="btn btn-default btn-sm da-tut-prev">' +
				desk_assistant.escape_html(__("Back")) +
				"</button>"
				: "") +
			(step < slides.length - 1
				? '<button type="button" class="btn btn-primary btn-sm da-tut-next">' +
				desk_assistant.escape_html(__("Next")) +
				"</button>"
				: '<button type="button" class="btn btn-primary btn-sm da-tut-done">' +
				desk_assistant.escape_html(__("Get Started")) +
				"</button>") +
			"</div>" +
			"</div>" +
			"</div>";
		const $slot = d.fields_dict.guide_html.$wrapper;
		$slot.html(html);
		$slot.find(".da-tut-dot").on("click", function () {
			step = parseInt($(this).attr("data-step") || "0", 10) || 0;
			render();
		});
		$slot.find(".da-tut-prev").on("click", function () {
			if (step > 0) {
				step -= 1;
				render();
			}
		});
		$slot.find(".da-tut-next").on("click", function () {
			if (step < slides.length - 1) {
				step += 1;
				render();
			}
		});
		$slot.find(".da-tut-done").on("click", function () {
			desk_assistant.mark_tutorial_seen();
			d.hide();
		});
		$slot.find(".da-tut-open-site").on("click", function () {
			desk_assistant.mark_tutorial_seen();
			d.hide();
			if (frappe.set_route) {
				frappe.set_route("Form", "AI Assistant Settings");
			}
		});
		$slot.find(".da-tut-open-user").on("click", function () {
			desk_assistant.mark_tutorial_seen();
			d.hide();
			desk_assistant.open_user_settings();
		});
	};

	render();
	d.show();
};

$(document).on("app_ready", function () {
	try {
		desk_assistant.start();
		desk_assistant.register_search();
	} catch (e) {
		console.error("Desk Assistant failed to start", e);
	}
});

if (window.frappe && frappe.app) {
	try {
		desk_assistant.start();
	} catch (e) {
		console.error("Desk Assistant failed to start", e);
	}
}
