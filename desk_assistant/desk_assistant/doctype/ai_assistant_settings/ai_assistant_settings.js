frappe.ui.form.on("AI Assistant Settings", {
	refresh(frm) {
		frm.page.set_indicator(
			frm.doc.enabled ? __("Enabled") : __("Disabled"),
			frm.doc.enabled ? "green" : "orange"
		);
		if (frm.fields_dict.default_api_key && frm.doc.default_api_key) {
			frm.set_df_property(
				"default_api_key",
				"description",
				__(
					"A site key is saved. Leave this field blank to keep it. Fetch models uses the saved key."
				)
			);
		}
		frm.set_intro(
			__(
				"Leave Allowed DocTypes empty so the assistant can ask about anything the user can already read in Desk (secrets stay blocked). Add rows only if you want a narrower AI than that user's Desk permissions."
			)
		);
		if (desk_assistant && desk_assistant.form) {
			desk_assistant.form.bind(frm, {
				provider: "default_provider",
				model: "default_model",
				api_key: "default_api_key",
				base_url: "default_base_url",
				source: "site",
			});
		}
		frm.add_custom_button(__("Test Connection"), () => {
			if (frm.is_dirty()) {
				frappe.show_alert({
					message: __("Save changes before testing the site default connection."),
					indicator: "orange",
				});
				return;
			}
			frappe.call({
				method: "desk_assistant.api.chat.test_connection",
				args: { use_site_default: 1 },
				freeze: true,
				freeze_message: __("Testing site default model…"),
				callback(r) {
					const msg = r.message || {};
					const who = [msg.provider, msg.model].filter(Boolean).join(" · ");
					const reply = msg.reply || __("Connected.");
					frappe.show_alert({
						message: who ? __("Site default ({0}): {1}", [who, reply]) : reply,
						indicator: "green",
					});
				},
			});
		});
		if (window.desk_assistant && desk_assistant.show_tutorial) {
			frm.add_custom_button(__("Quick Guide"), () => {
				desk_assistant.show_tutorial(true);
			});
		}
		if (window.desk_assistant && desk_assistant.maybe_show_tutorial) {
			desk_assistant.maybe_show_tutorial(true);
		}
	},
	before_save(frm) {
		if (desk_assistant && desk_assistant.form && desk_assistant.form.flush_model_input) {
			desk_assistant.form.flush_model_input(frm);
		}
	},
	after_save(frm) {
		if (window.desk_assistant && desk_assistant.sync_live_status) {
			desk_assistant.sync_live_status(!!frm.doc.enabled, function (status) {
				if (!status || !status.enabled) {
					return;
				}
				const site_model = (frm.doc.default_model || "").trim();
				const site_provider = (frm.doc.default_provider || "").trim();
				if (
					status.source === "user" &&
					((site_model && status.model !== site_model) ||
						(site_provider && status.provider !== site_provider))
				) {
					const active_label = [status.provider, status.model].filter(Boolean).join(" · ");
					frappe.show_alert({
						message: __(
							"Site default saved. Your chat currently uses your personal User AI Settings ({0}). Switch to Site default in User AI Settings to use this model.",
							[active_label]
						),
						indicator: "blue",
					});
				}
			});
		}
	},
	fetch_models(frm) {
		if (desk_assistant && desk_assistant.form) {
			desk_assistant.form.fetch_models(frm, false);
		}
	},
	default_provider(frm) {
		if (desk_assistant && desk_assistant.form) {
			desk_assistant.form.apply_defaults(frm, true);
			desk_assistant.form.fetch_models(frm, false);
		}
	},
	default_api_key(frm) {
		if (desk_assistant && desk_assistant.form) {
			desk_assistant.form.fetch_models(frm, true);
		}
	},
	default_base_url(frm) {
		const refetch = ["openai_compatible", "ollama", "groq", "openrouter"];
		if (desk_assistant && desk_assistant.form && refetch.includes(frm.doc.default_provider)) {
			desk_assistant.form.fetch_models(frm, true);
		}
	},
});
