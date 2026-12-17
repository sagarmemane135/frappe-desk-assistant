frappe.listview_settings["AI Assistant Audit Log"] = {
	add_fields: ["error", "row_count", "duration_ms"],
	onload(listview) {
		listview.page.add_inner_button(__("Errors Only"), () => {
			const has_err_filter = (listview.filter_area.get() || []).some(
				(f) => f[1] === "error" && f[2] === "is" && f[3] === "set"
			);
			if (has_err_filter) {
				listview.filter_area.remove("error");
			} else {
				listview.filter_area.add([["AI Assistant Audit Log", "error", "is", "set"]]);
			}
		});
	},
	get_indicator(doc) {
		if (doc.error) {
			return [__("Error"), "red", "error,is,set"];
		}
		return [__("OK"), "green", "error,is,not set"];
	},
};

