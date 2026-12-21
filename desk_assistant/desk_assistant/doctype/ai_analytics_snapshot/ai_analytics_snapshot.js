// Copyright (c) 2026, Desk Assistant and contributors
// For license information, please see license.txt

frappe.ui.form.on("AI Analytics Snapshot", {
	refresh(frm) {
		const field = frm.get_field("preview_html");
		if (!field) {
			return;
		}
		const md = frm.doc.summary_markdown || "";
		if (window.desk_assistant && typeof desk_assistant.format_reply === "function") {
			const html =
				'<div class="da-snapshot-render desk-assistant-bubble assistant">' +
				desk_assistant.format_reply(md, { live: false }) +
				"</div>";
			field.$wrapper.html(html);
			if (typeof desk_assistant.mount_charts === "function") {
				setTimeout(() => desk_assistant.mount_charts(field.$wrapper, true), 50);
			}
			field.$wrapper
				.off("click.da_snap")
				.on("click.da_snap", ".da-table-csv", function (e) {
					e.preventDefault();
					const table = $(this).closest(".da-table-card").find("table")[0];
					if (desk_assistant.download_table_csv) desk_assistant.download_table_csv(table);
				})
				.on("click.da_snap", "th.da-sortable", function (e) {
					e.preventDefault();
					const $th = $(this);
					const table = $th.closest("table")[0];
					const col = parseInt($th.attr("data-da-col"), 10);
					const is_num = $th.attr("data-da-num") === "1";
					if (!Number.isNaN(col) && desk_assistant.sort_table_by_col) {
						desk_assistant.sort_table_by_col(table, col, is_num);
					}
				});
		} else {
			field.$wrapper.html(
				'<pre style="white-space:pre-wrap;font-size:13px;">' +
					frappe.utils.escape_html(md) +
					"</pre>"
			);
		}
		if (!frm.is_new()) {
			frm.add_custom_button(__("Copy Link"), () => {
				const url = window.location.origin + "/app/ai-analytics-snapshot/" + encodeURIComponent(frm.doc.name);
				frappe.utils.copy_to_clipboard(url);
				frappe.show_alert({ message: __("Snapshot link copied"), indicator: "green" });
			});
		}
	},
});
