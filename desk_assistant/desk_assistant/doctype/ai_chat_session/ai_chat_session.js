// Copyright (c) 2026, Desk Assistant and contributors
// For license information, please see license.txt

frappe.ui.form.on("AI Chat Session", {
	refresh(frm) {
		if (!frm.is_new()) {
			if (window.desk_assistant && (desk_assistant.open_session || desk_assistant.open)) {
				frm.add_custom_button(__("Open in Assistant"), () => {
					if (desk_assistant.open_session) {
						desk_assistant.open_session(frm.doc.name);
					} else {
						desk_assistant.open();
					}
				});
				frm.change_custom_button_type(__("Open in Assistant"), null, "primary");
			}
			const is_open = frm.doc.status === "Open";
			const next_status = is_open ? "Closed" : "Open";
			frm.add_custom_button(is_open ? __("Close Chat") : __("Reopen Chat"), () => {
				frm.set_value("status", next_status).then(() => frm.save());
			});
		}
		frm.set_df_property("messages", "read_only", 1);
		const grid = frm.fields_dict.messages?.grid;
		if (!grid) {
			return;
		}
		grid.cannot_add_rows = true;
		grid.cannot_delete_rows = true;
		grid.refresh();
		const payload = grid.grid_rows?.[0]?.docfields?.find((df) => df.fieldname === "tool_payload");
		if (payload) {
			payload.read_only = 1;
		}
	},
});
