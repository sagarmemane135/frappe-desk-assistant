frappe.listview_settings["AI Assistant Audit Log"] = {
	add_fields: ["error", "row_count", "duration_ms"],
	get_indicator(doc) {
		if (doc.error) {
			return [__("Error"), "red", "error,is,set"];
		}
		return [__("OK"), "green", "error,is,not set"];
	},
};

