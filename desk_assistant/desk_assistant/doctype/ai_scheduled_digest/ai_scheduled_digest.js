// Copyright (c) 2026, Desk Assistant and contributors
// For license information, please see license.txt

frappe.ui.form.on("AI Scheduled Digest", {
	refresh(frm) {
		if (!frm.is_new()) {
			frm.add_custom_button(__("Run Digest Now"), () => {
				frappe.call({
					method: "desk_assistant.utils.digests.run_digest_now",
					args: { name: frm.doc.name },
					freeze: true,
					freeze_message: __("Running analytics digest…"),
					callback(r) {
						frm.reload_doc();
						const snap = r.message && r.message.snapshot;
						frappe.show_alert({
							message: snap
								? __("Digest completed. Snapshot: {0}", [snap])
								: __("Digest completed."),
							indicator: "green",
						});
					},
				});
			});
		}
	},
});
