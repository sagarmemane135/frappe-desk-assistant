// Copyright (c) 2026, Desk Assistant and contributors
// For license information, please see license.txt

frappe.ui.form.on("AI Assistant Audit Log", {
	onload(frm) {
		frm.disable_save();
	},
	refresh(frm) {
		frm.disable_save();
		frm.set_read_only();
		frm.page.set_indicator(
			frm.doc.error ? __("Error") : __("OK"),
			frm.doc.error ? "red" : "green"
		);
		if (frm.doc.session) {
			frm.add_custom_button(__("Open Chat Session"), () => {
				frappe.set_route("Form", "AI Chat Session", frm.doc.session);
			});
		}
		if (frm.doc.target_doctype) {
			frm.add_custom_button(__("View DocType List"), () => {
				frappe.set_route("List", frm.doc.target_doctype);
			});
		}
		const ctrl = frm.fields_dict.arguments;
		if (ctrl?.editor) {
			ctrl.editor.setReadOnly(true);
			ctrl.ace_editor_target && $(ctrl.ace_editor_target).css("pointer-events", "none");
		}
	},
});
