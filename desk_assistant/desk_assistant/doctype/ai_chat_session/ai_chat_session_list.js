frappe.listview_settings["AI Chat Session"] = {
	get_indicator(doc) {
		if (doc.status === "Open") {
			return [__("Open"), "green", "status,=,Open"];
		}
		return [__("Closed"), "grey", "status,=,Closed"];
	},
};

