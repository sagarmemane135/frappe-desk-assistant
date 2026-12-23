// Phase 1 Analytics UI extensions for Desk Assistant:
// - Multi-series charts (datasets + stacked) & chart-to-table toggle
// - KPI Number Card blocks (```kpi)
// - Sortable, CSV-exportable markdown tables
// - Full-page Analytics Workspace mode (Flow-inspired expand)

frappe.provide("desk_assistant");

(function () {
	const da = desk_assistant;

	da.ICONS = da.ICONS || {};
	da.ICONS.expand =
		'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>';
	da.ICONS.compress =
		'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="4 14 10 14 10 20"/><polyline points="20 10 14 10 14 4"/><line x1="14" y1="10" x2="21" y2="3"/><line x1="3" y1="21" x2="10" y2="14"/></svg>';
	da.ICONS.download =
		'<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>';
	da.ICONS.table =
		'<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="9" x2="21" y2="9"/><line x1="3" y1="15" x2="21" y2="15"/><line x1="9" y1="3" x2="9" y2="21"/></svg>';
	da.ICONS.slash =
		'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/></svg>';
	da.ICONS.pin =
		'<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/></svg>';
	da.ICONS.share =
		'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/></svg>';
	da.ICONS.refresh =
		'<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>';
	da.ICONS.more =
		'<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.75"/><circle cx="12" cy="12" r="1.75"/><circle cx="19" cy="12" r="1.75"/></svg>';
	da.ICONS.menu =
		'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/></svg>';

	da.MAX_CHART_SERIES = 6;
	da.MAX_KPI_CARDS = 8;

	// ------------------------------------------------------------------
	// 1. Live fence stripping & fast typewriter for tables / large replies
	// ------------------------------------------------------------------
	da.strip_chart_fences = function (text) {
		return String(text || "").replace(/```(?:chart|kpi)[^\n]*\n[\s\S]*?(```|$)/gi, "");
	};

	da.type_slice_len = function (q) {
		if (!q) {
			return 0;
		}
		// Flush markdown table lines and fenced blocks (chart/kpi/code) rapidly
		// so tables appear smoothly instead of crawling character-by-character.
		if (q.charAt(0) === "|" || q.startsWith("```") || q.indexOf("\n|") !== -1) {
			const nl = q.indexOf("\n");
			if (nl >= 0 && nl < 400) {
				return nl + 1;
			}
			return Math.min(q.length, 240);
		}
		if (q.length > 800) {
			return Math.min(q.length, 180);
		}
		if (q.length > 300) {
			return Math.min(q.length, 64);
		}
		if (q.length > 120) {
			return 18;
		}
		return Math.min(q.length, 6);
	};

	// Clean markdown block spacing so white-space:pre-wrap on .desk-assistant-bubble
	// never inserts huge blank gaps between headings, tables, charts, and KPI cards.
	da.format_markdown = function (text) {
		const lines = String(text || "").split("\n");
		const out = [];
		let i = 0;
		while (i < lines.length) {
			if (!String(lines[i] || "").trim()) {
				i += 1;
				continue;
			}
			if (da._is_table_start(lines, i)) {
				const block = [lines[i], lines[i + 1]];
				i += 2;
				while (i < lines.length && da._is_table_row(lines[i])) {
					block.push(lines[i]);
					i += 1;
				}
				out.push(da.format_table(block));
				continue;
			}
			if (da._heading_match(lines[i])) {
				out.push(da.format_heading(lines[i]));
				i += 1;
				continue;
			}
			if (da._is_hr(lines[i])) {
				out.push('<hr class="desk-assistant-hr">');
				i += 1;
				continue;
			}
			if (da._is_ul(lines[i])) {
				const items = [];
				while (i < lines.length && da._is_ul(lines[i])) {
					items.push(
						"<li>" +
							da.format_inline(String(lines[i]).replace(/^\s*[-*+]\s+/, "")) +
							"</li>"
					);
					i += 1;
				}
				out.push('<ul class="desk-assistant-list">' + items.join("") + "</ul>");
				continue;
			}
			if (da._is_ol(lines[i])) {
				const items = [];
				while (i < lines.length && da._is_ol(lines[i])) {
					items.push(
						"<li>" +
							da.format_inline(String(lines[i]).replace(/^\s*\d+[.)]\s+/, "")) +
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
				String(lines[i] || "").trim() &&
				!da._is_table_start(lines, i) &&
				!da._heading_match(lines[i]) &&
				!da._is_hr(lines[i]) &&
				!da._is_ul(lines[i]) &&
				!da._is_ol(lines[i])
			) {
				chunk.push(lines[i]);
				i += 1;
			}
			if (chunk.length) {
				out.push('<p class="da-md-p">' + da.format_inline(chunk.join("\n")) + "</p>");
			}
		}
		return out.join("");
	};

	// ------------------------------------------------------------------
	// 2. KPI Number Cards (```kpi)
	// ------------------------------------------------------------------
	da.is_safe_desk_href = function (href) {
		const s = String(href || "").trim();
		if (!s) {
			return false;
		}
		return (s.startsWith("/app/") || s.startsWith("/desk/")) && !/[\s"'<>]/.test(s);
	};

	da.normalize_kpi_spec = function (raw) {
		let spec = raw;
		if (typeof raw === "string") {
			spec = da.parse_chart_json(raw);
		}
		if (!spec) {
			return null;
		}
		let title = "";
		let items = null;
		if (Array.isArray(spec)) {
			items = spec;
		} else if (typeof spec === "object") {
			title = String(spec.title || "").trim().slice(0, 80);
			items = Array.isArray(spec.cards)
				? spec.cards
				: Array.isArray(spec.kpis)
					? spec.kpis
					: Array.isArray(spec.items)
						? spec.items
						: null;
		}
		if (!Array.isArray(items) || !items.length) {
			return null;
		}
		const cards = [];
		for (let i = 0; i < Math.min(items.length, da.MAX_KPI_CARDS); i++) {
			const c = items[i];
			if (!c || typeof c !== "object") {
				continue;
			}
			const label = String(c.label || c.title || "").trim().slice(0, 64);
			const raw_val = c.value != null ? c.value : c.formatted_value;
			if (!label || raw_val == null || String(raw_val).trim() === "") {
				continue;
			}
			const value =
				typeof raw_val === "number" ? raw_val.toLocaleString() : String(raw_val).trim().slice(0, 48);
			const delta = c.delta != null ? String(c.delta).trim().slice(0, 32) : "";
			let trend = String(c.trend || "").trim().toLowerCase();
			const is_empty_delta = !delta || /^[-—–]+$|^n\/?a$|^0(?:\.0+)?%?$/i.test(delta);
			if (is_empty_delta) {
				trend = "flat";
			} else if (trend !== "up" && trend !== "down" && trend !== "flat") {
				if (delta.startsWith("+")) {
					trend = "up";
				} else if (delta.startsWith("-") || delta.startsWith("−")) {
					trend = "down";
				} else {
					trend = "flat";
				}
			}
			const subtitle = c.subtitle != null ? String(c.subtitle).trim().slice(0, 64) : "";
			const href = da.is_safe_desk_href(c.href) ? String(c.href).trim() : "";
			cards.push({ label, value, delta, trend, subtitle, href });
		}
		if (!cards.length) {
			return null;
		}
		return { title, cards };
	};

	da.render_kpi_block = function (spec) {
		if (!spec || !spec.cards || !spec.cards.length) {
			return "";
		}
		let html =
			'<div class="da-kpi-wrap" data-kpi-spec="' +
			encodeURIComponent(JSON.stringify(spec)) +
			'">';
		html +=
			'<div class="da-kpi-head">' +
			'<div class="da-kpi-title">' +
			da.escape_html(spec.title || __("KPI Summary")) +
			"</div>" +
			'<button type="button" class="da-pin-btn da-pin-kpi" title="' +
			da.escape_html(__("Pin KPI cards")) +
			'" aria-label="' +
			da.escape_html(__("Pin KPI cards")) +
			'">' +
			da.ICONS.pin +
			"</button>" +
			"</div>";
		html += '<div class="da-kpi-grid">';
		spec.cards.forEach(function (card) {
			const tag_open = card.href
				? '<a class="da-kpi-card is-link" href="' +
					da.escape_html(card.href) +
					'" data-da-desk-href="' +
					da.escape_html(card.href) +
					'">'
				: '<div class="da-kpi-card">';
			const tag_close = card.href ? "</a>" : "</div>";
			html += tag_open;
			html += '<div class="da-kpi-label">' + da.escape_html(card.label) + "</div>";
			html += '<div class="da-kpi-value">' + da.escape_html(card.value) + "</div>";
			if (card.delta || card.subtitle) {
				html += '<div class="da-kpi-foot">';
				if (card.delta) {
					html +=
						'<span class="da-kpi-delta is-' +
						da.escape_html(card.trend || "flat") +
						'">' +
						da.escape_html(card.delta) +
						"</span>";
				}
				if (card.subtitle) {
					html += '<span class="da-kpi-sub">' + da.escape_html(card.subtitle) + "</span>";
				}
				html += "</div>";
			}
			html += tag_close;
		});
		html += "</div></div>";
		return html;
	};

	// ------------------------------------------------------------------
	// 3. Multi-Series Charts & Chart/Table View Toggle
	// ------------------------------------------------------------------
	da.normalize_chart_spec = function (raw) {
		let spec = raw;
		if (typeof raw === "string") {
			spec = da.parse_chart_json(raw);
		}
		if (!spec || typeof spec !== "object") {
			return null;
		}
		let type = String(spec.type || "bar").toLowerCase();
		if (!da.CHART_TYPES[type]) {
			return null;
		}
		const labels = Array.isArray(spec.labels)
			? spec.labels
			: spec.datasets && spec.datasets[0] && Array.isArray(spec.datasets[0].labels)
				? spec.datasets[0].labels
				: null;
		if (!Array.isArray(labels) || !labels.length) {
			return null;
		}

		let raw_datasets = [];
		if (Array.isArray(spec.datasets) && spec.datasets.length) {
			raw_datasets = spec.datasets.slice(0, da.MAX_CHART_SERIES);
		} else if (Array.isArray(spec.values)) {
			raw_datasets = [{ name: spec.title || __("Value"), values: spec.values }];
		} else {
			return null;
		}

		// Keep only datasets with valid value arrays
		raw_datasets = raw_datasets.filter(function (ds) {
			return ds && Array.isArray(ds.values) && ds.values.length > 0;
		});
		if (!raw_datasets.length) {
			return null;
		}

		// Pie/donut only support a single dataset; fall back to bar for multi-series
		const is_multi = raw_datasets.length > 1;
		if (is_multi && (type === "pie" || type === "donut")) {
			type = "bar";
		}

		const max_points = Math.min(labels.length, da.MAX_CHART_POINTS);
		const max_lab = type === "pie" || type === "donut" ? 28 : 14;
		const out_labels = [];
		const full_labels = [];
		const out_datasets = raw_datasets.map(function (ds, idx) {
			return {
				name: String(ds.name || __("Series {0}", [idx + 1])).slice(0, 40),
				values: [],
			};
		});

		for (let i = 0; i < max_points; i++) {
			const parsed_vals = raw_datasets.map(function (ds) {
				return da.parse_number(ds.values[i]);
			});
			// Require at least one valid number at this index; fill missing in multi-series with 0
			const any_valid = parsed_vals.some(function (v) {
				return v != null;
			});
			if (!any_valid) {
				continue;
			}
			const clean = String(labels[i] == null ? "" : labels[i])
				.replace(/[*`<>]/g, "")
				.trim();
			const full = clean || String(i + 1);
			const lab = full.length > max_lab ? full.slice(0, max_lab - 1) + "…" : full;
			full_labels.push(full);
			out_labels.push(lab);
			for (let s = 0; s < out_datasets.length; s++) {
				out_datasets[s].values.push(parsed_vals[s] == null ? 0 : parsed_vals[s]);
			}
		}

		if (out_labels.length < 2) {
			return null;
		}
		return {
			type: type,
			title: String(spec.title || "").slice(0, 80),
			labels: out_labels,
			full_labels:
				Array.isArray(spec.full_labels) && spec.full_labels.length === out_labels.length
					? spec.full_labels
					: full_labels,
			values: out_datasets[0].values,
			datasets: out_datasets,
			stacked: !!spec.stacked,
			view: spec.view === "table" ? "table" : "chart",
		};
	};

	da.series_legend = function (spec) {
		const wrap = document.createElement("div");
		wrap.className = "da-series-legend";
		(spec.datasets || []).forEach(function (ds, idx) {
			const item = document.createElement("span");
			item.className = "da-series-legend-item";
			const dot = document.createElement("span");
			dot.className = "da-series-legend-dot";
			dot.style.background = da.CHART_COLORS[idx % da.CHART_COLORS.length];
			const name = document.createElement("span");
			name.textContent = ds.name;
			item.appendChild(dot);
			item.appendChild(name);
			wrap.appendChild(item);
		});
		return wrap;
	};

	da.build_chart_data_table = function (spec) {
		const wrap = document.createElement("div");
		wrap.className = "da-chart-table-view";
		const datasets = spec.datasets && spec.datasets.length ? spec.datasets : [{ name: __("Value"), values: spec.values || [] }];
		let html = '<table class="desk-assistant-table"><thead><tr>';
		html += "<th>" + da.escape_html(__("Category")) + "</th>";
		datasets.forEach(function (ds) {
			html += '<th class="da-num">' + da.escape_html(ds.name || __("Value")) + "</th>";
		});
		html += "</tr></thead><tbody>";
		const labs = spec.full_labels || spec.labels || [];
		for (let i = 0; i < labs.length; i++) {
			html += "<tr><td>" + da.escape_html(labs[i]) + "</td>";
			datasets.forEach(function (ds) {
				const v = ds.values && ds.values[i] != null ? ds.values[i] : "";
				const fmt = typeof v === "number" ? v.toLocaleString() : String(v);
				html += '<td class="da-num">' + da.escape_html(fmt) + "</td>";
			});
			html += "</tr>";
		}
		html += "</tbody></table>";
		wrap.innerHTML = html;
		return wrap;
	};

	da.chart_header = function (el, spec) {
		const bar = document.createElement("div");
		bar.className = "desk-assistant-chart-header";
		const title = document.createElement("div");
		title.className = "desk-assistant-chart-title";
		title.textContent = spec.title || __("Chart");
		bar.appendChild(title);

		const is_multi = Array.isArray(spec.datasets) && spec.datasets.length > 1;
		const kinds = is_multi ? ["bar", "line"] : ["bar", "line", "pie", "donut"];

		const tools = document.createElement("div");
		tools.className = "desk-assistant-chart-tools";
		kinds.forEach(function (kind) {
			const btn = document.createElement("button");
			btn.type = "button";
			btn.className = "da-chart-type" + (spec.view !== "table" && spec.type === kind ? " is-active" : "");
			btn.textContent = kind.charAt(0).toUpperCase() + kind.slice(1);
			btn.title = __("Switch to {0} chart", [kind]);
			btn.addEventListener("click", function (e) {
				e.preventDefault();
				if (spec.view !== "table" && spec.type === kind) {
					return;
				}
				const next = Object.assign({}, spec, { type: kind, view: "chart" });
				el.setAttribute("data-spec", encodeURIComponent(JSON.stringify(next)));
				da.mount_charts($(el).parent(), true);
			});
			tools.appendChild(btn);
		});

		// Data Table toggle
		const tbl = document.createElement("button");
		tbl.type = "button";
		tbl.className = "da-chart-type da-chart-tbl-toggle" + (spec.view === "table" ? " is-active" : "");
		tbl.innerHTML = da.ICONS.table;
		tbl.title = spec.view === "table" ? __("Show chart") : __("View as table");
		tbl.setAttribute("aria-label", tbl.title);
		tbl.addEventListener("click", function (e) {
			e.preventDefault();
			const next = Object.assign({}, spec, { view: spec.view === "table" ? "chart" : "table" });
			el.setAttribute("data-spec", encodeURIComponent(JSON.stringify(next)));
			da.mount_charts($(el).parent(), true);
		});
		tools.appendChild(tbl);

		// CSV export for chart data
		const csv = document.createElement("button");
		csv.type = "button";
		csv.className = "da-chart-dl";
		csv.textContent = "CSV";
		csv.title = __("Download CSV");
		csv.addEventListener("click", function (e) {
			e.preventDefault();
			da.download_chart_csv(spec);
		});
		tools.appendChild(csv);

		// Pin chart widget
		const pin = document.createElement("button");
		pin.type = "button";
		pin.className = "da-chart-dl da-pin-chart";
		pin.innerHTML = da.ICONS.pin;
		pin.title = __("Pin widget");
		pin.setAttribute("aria-label", __("Pin widget"));
		pin.addEventListener("click", function (e) {
			e.preventDefault();
			da.pin_widget_from_el(el, "Chart", spec, spec.title || __("Pinned Chart"));
		});
		tools.appendChild(pin);

		// SVG download (when chart view is active)
		if (spec.view !== "table") {
			const dl = document.createElement("button");
			dl.type = "button";
			dl.className = "da-chart-dl";
			dl.textContent = "↓";
			dl.title = __("Download SVG");
			dl.addEventListener("click", function (e) {
				e.preventDefault();
				da.download_chart_svg(el, spec.title);
			});
			tools.appendChild(dl);
		}
		bar.appendChild(tools);
		return bar;
	};

	da.mount_charts = function ($root, force) {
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
			if (!da.chart_needs_mount(el, force)) {
				return;
			}
			let spec = null;
			try {
				spec = da.normalize_chart_spec(
					JSON.parse(decodeURIComponent(el.getAttribute("data-spec") || ""))
				);
			} catch (e) {
				return;
			}
			if (!spec) {
				return;
			}
			da.unmount_chart(el);
			el.innerHTML = "";
			el.appendChild(da.chart_header(el, spec));

			if (spec.view === "table") {
				el.appendChild(da.build_chart_data_table(spec));
				el.setAttribute("data-mounted", "1");
				return;
			}

			const pie = spec.type === "pie" || spec.type === "donut";
			const is_multi = Array.isArray(spec.datasets) && spec.datasets.length > 1;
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
			const datasets =
				Array.isArray(spec.datasets) && spec.datasets.length
					? spec.datasets
					: [{ name: spec.title || __("Value"), values: spec.values }];
			const args = {
				title: "",
				data: {
					labels: spec.labels,
					datasets: pie ? [datasets[0]] : datasets,
				},
				type: spec.type,
				height: da.chart_height(el, spec),
				colors: da.CHART_COLORS,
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
				args.barOptions = {
					spaceRatio: spec.labels.length > 8 ? 0.42 : 0.28,
					stacked: spec.stacked ? 1 : 0,
				};
				args.lineOptions = {
					hideDots: spec.labels.length > 10,
					regionFill: is_multi ? 0 : 1,
					dotSize: 4,
				};
			}
			try {
				el._daChart = new frappe.Chart(host, args);
				if (pie) {
					el.appendChild(da.chart_legend(spec));
				} else if (is_multi) {
					el.appendChild(da.series_legend(spec));
				}
				el.setAttribute("data-mounted", "1");
				if (host.offsetWidth < 40) {
					retry = true;
				}
			} catch (err) {
				da.unmount_chart(el);
				retry = true;
			}
		});
		if (retry) {
			da._chart_retries = (da._chart_retries || 0) + 1;
			if (da._chart_retries > 8) {
				return;
			}
			clearTimeout(da._chart_retry);
			da._chart_retry = setTimeout(function () {
				da.mount_charts($("#desk-assistant-messages"), true);
			}, 120);
		} else {
			da._chart_retries = 0;
		}
		da.schedule_scroll();
	};

	// ------------------------------------------------------------------
	// 4. Extend format_reply to recognize ```kpi alongside ```chart
	// ------------------------------------------------------------------
	da.format_reply = function (text, opts) {
		const live = !!(opts && opts.live);
		const src = String(text || "");
		if (live) {
			return da.format_markdown(da.linkify_docs(da.strip_chart_fences(src)));
		}
		const parts = [];
		const re = /```([A-Za-z0-9_-]*)[^\n]*\n([\s\S]*?)```/g;
		let last = 0;
		let match;
		while ((match = re.exec(src))) {
			if (match.index > last) {
				const md_chunk = src.slice(last, match.index);
				if (md_chunk.trim()) {
					parts.push({ kind: "md", text: md_chunk });
				}
			}
			const lang = (match[1] || "").toLowerCase();
			if (lang === "chart") {
				parts.push({ kind: "chart", json: match[2] });
			} else if (lang === "kpi") {
				parts.push({ kind: "kpi", json: match[2] });
			} else {
				parts.push({ kind: "code", lang: lang, text: match[2] });
			}
			last = match.index + match[0].length;
		}
		if (last < src.length) {
			const tail = src.slice(last);
			if (tail.trim()) {
				parts.push({ kind: "md", text: tail });
			}
		}
		if (!parts.length) {
			return da.format_markdown(da.linkify_docs(src));
		}
		return parts
			.map(function (part) {
				if (part.kind === "chart") {
					const spec = da.normalize_chart_spec(part.json);
					return spec ? da.chart_placeholder(spec) : "";
				}
				if (part.kind === "kpi") {
					const kpi = da.normalize_kpi_spec(part.json);
					return kpi ? da.render_kpi_block(kpi) : "";
				}
				if (part.kind === "code") {
					const body = da.escape_html(String(part.text || "").replace(/\n$/, ""));
					const lang = da.escape_html(part.lang || "");
					return (
						'<div class="da-code-wrap">' +
						'<div class="da-code-head">' +
						'<span class="da-code-lang">' +
						(lang || da.escape_html(__("code"))) +
						"</span>" +
						'<button type="button" class="da-icon-btn da-code-copy" title="' +
						da.escape_html(__("Copy code")) +
						'" aria-label="' +
						da.escape_html(__("Copy code")) +
						'">' +
						da.ICONS.copy +
						"</button>" +
						"</div>" +
						'<pre class="desk-assistant-code"><code>' +
						body +
						"</code></pre>" +
						"</div>"
					);
				}
				return da.format_markdown(da.linkify_docs(part.text));
			})
			.join("");
	};

	// ------------------------------------------------------------------
	// 5. Sortable, CSV-Exportable Tables
	// ------------------------------------------------------------------
	da._csv_escape = function (val) {
		const s = String(val == null ? "" : val).replace(/\r?\n/g, " ").trim();
		if (/[",]/.test(s)) {
			return '"' + s.replace(/"/g, '""') + '"';
		}
		return s;
	};

	da._trigger_csv_download = function (rows, filename) {
		if (!rows || !rows.length) {
			return;
		}
		const csv =
			"\ufeff" +
			rows
				.map(function (r) {
					return r.map(da._csv_escape).join(",");
				})
				.join("\n");
		try {
			const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
			const url = URL.createObjectURL(blob);
			const a = document.createElement("a");
			a.href = url;
			a.download = (filename || "analytics").replace(/[^a-z0-9_-]+/gi, "-").toLowerCase() + ".csv";
			document.body.appendChild(a);
			a.click();
			document.body.removeChild(a);
			setTimeout(function () {
				URL.revokeObjectURL(url);
			}, 1000);
		} catch (e) {
			// ignore download errors
		}
	};

	da.download_chart_csv = function (spec) {
		const datasets =
			spec.datasets && spec.datasets.length
				? spec.datasets
				: [{ name: spec.title || __("Value"), values: spec.values || [] }];
		const header = [__("Category")].concat(
			datasets.map(function (ds) {
				return ds.name || __("Value");
			})
		);
		const rows = [header];
		const labs = spec.full_labels || spec.labels || [];
		for (let i = 0; i < labs.length; i++) {
			const row = [labs[i]];
			datasets.forEach(function (ds) {
				row.push(ds.values && ds.values[i] != null ? ds.values[i] : "");
			});
			rows.push(row);
		}
		da._trigger_csv_download(rows, spec.title || "chart-data");
	};

	da.download_table_csv = function (tableEl) {
		if (!tableEl) {
			return;
		}
		const rows = [];
		tableEl.querySelectorAll("tr").forEach(function (tr) {
			const cells = [];
			tr.querySelectorAll("th, td").forEach(function (cell) {
				cells.push((cell.textContent || "").replace(/[▲▼↕]\s*$/, "").trim());
			});
			if (cells.length) {
				rows.push(cells);
			}
		});
		da._trigger_csv_download(rows, "table-export");
	};

	da.sort_table_by_col = function (tableEl, colIdx, isNum) {
		const tbody = tableEl && tableEl.querySelector("tbody");
		if (!tbody) {
			return;
		}
		const ths = tableEl.querySelectorAll("thead th");
		const th = ths[colIdx];
		const prev_dir = th ? th.getAttribute("data-sort-dir") : "";
		const next_dir = prev_dir === "asc" ? "desc" : "asc";
		ths.forEach(function (h) {
			h.removeAttribute("data-sort-dir");
		});
		if (th) {
			th.setAttribute("data-sort-dir", next_dir);
		}
		const trs = Array.from(tbody.querySelectorAll("tr"));
		trs.sort(function (a, b) {
			const a_txt = ((a.children[colIdx] && a.children[colIdx].textContent) || "").trim();
			const b_txt = ((b.children[colIdx] && b.children[colIdx].textContent) || "").trim();
			let cmp = 0;
			if (isNum) {
				const an = da.parse_number(a_txt);
				const bn = da.parse_number(b_txt);
				if (an != null && bn != null) {
					cmp = an - bn;
				} else {
					cmp = a_txt.localeCompare(b_txt, undefined, { numeric: true, sensitivity: "base" });
				}
			} else {
				cmp = a_txt.localeCompare(b_txt, undefined, { numeric: true, sensitivity: "base" });
			}
			return next_dir === "asc" ? cmp : -cmp;
		});
		trs.forEach(function (tr) {
			tbody.appendChild(tr);
		});
	};

	da.format_table = function (lines) {
		const rows = [];
		for (let i = 0; i < lines.length; i++) {
			if (da._is_table_sep(lines[i])) {
				continue;
			}
			rows.push(da._split_table_row(lines[i]));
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
				if (da._is_numeric_cell(cell)) {
					hits += 1;
				}
			}
			num_cols[c] = total > 0 && hits === total;
		}
		const data_rows = Math.max(0, rows.length - 1);
		let html = '<div class="da-table-card">';
		html +=
			'<div class="da-table-bar">' +
			'<span class="da-table-meta">' +
			da.escape_html(data_rows === 1 ? __("1 row") : __("{0} rows", [String(data_rows)])) +
			"</span>" +
			'<span class="da-table-actions">' +
			'<button type="button" class="da-table-csv da-pin-table" title="' +
			da.escape_html(__("Pin table widget")) +
			'">' +
			da.ICONS.pin +
			"<span>" +
			da.escape_html(__("Pin")) +
			"</span></button>" +
			'<button type="button" class="da-table-csv" title="' +
			da.escape_html(__("Export CSV")) +
			'">' +
			da.ICONS.download +
			"<span>" +
			da.escape_html(__("CSV")) +
			"</span></button>" +
			"</span>" +
			"</div>";
		html += '<div class="desk-assistant-table-wrap"><table class="desk-assistant-table"><thead><tr>';
		for (let c = 0; c < width; c++) {
			const cls = num_cols[c] ? "da-num da-sortable" : "da-sortable";
			html +=
				'<th class="' +
				cls +
				'" data-da-col="' +
				c +
				'" data-da-num="' +
				(num_cols[c] ? "1" : "0") +
				'" title="' +
				da.escape_html(__("Click to sort")) +
				'">' +
				'<span class="da-th-label">' +
				da.format_inline(rows[0][c] || "") +
				'</span><span class="da-sort-ind" aria-hidden="true"></span></th>';
		}
		html += "</tr></thead><tbody>";
		for (let r = 1; r < rows.length; r++) {
			html += "<tr>";
			for (let c = 0; c < width; c++) {
				const cls = num_cols[c] ? ' class="da-num"' : "";
				html += "<td" + cls + ">" + da.format_inline(rows[r][c] || "") + "</td>";
			}
			html += "</tr>";
		}
		html += "</tbody></table></div></div>";
		return html;
	};

	// ------------------------------------------------------------------
	// 6. Full-Page Analytics Workspace Mode (Opens in New Tab + URL State)
	// ------------------------------------------------------------------
	da._is_fullscreen = false;
	da.RAIL_STORAGE_KEY = "desk_assistant_rail_collapsed";

	da._url_params = function () {
		try {
			return new URLSearchParams(window.location.search || "");
		} catch (e) {
			return new URLSearchParams();
		}
	};

	da._is_full_tab_url = function () {
		return da._url_params().get("da_full") === "1";
	};

	da.sync_full_url = function (opts) {
		if (!da._is_fullscreen || !window.history || !window.history.replaceState) {
			return;
		}
		try {
			const url = new URL(window.location.href);
			url.searchParams.set("da_full", "1");
			const sess = (opts && opts.session !== undefined ? opts.session : da.session) || "";
			if (sess) {
				url.searchParams.set("da_session", sess);
			} else {
				url.searchParams.delete("da_session");
			}
			const view = opts && opts.view !== undefined ? opts.view : $("#desk-assistant-panel").hasClass("is-widgets") ? "widgets" : "";
			if (view) {
				url.searchParams.set("da_view", view);
			} else {
				url.searchParams.delete("da_view");
			}
			window.history.replaceState({}, "", url.pathname + url.search + url.hash);
		} catch (e) {
			// ignore URL update errors
		}
	};

	da.clear_full_url = function () {
		if (!window.history || !window.history.replaceState) {
			return;
		}
		try {
			const url = new URL(window.location.href);
			url.searchParams.delete("da_full");
			url.searchParams.delete("da_session");
			url.searchParams.delete("da_view");
			window.history.replaceState({}, "", url.pathname + url.search + url.hash);
		} catch (e) {
			// ignore
		}
	};

	da.open_fullscreen_tab = function () {
		const params = new URLSearchParams();
		params.set("da_full", "1");
		if (da.session) {
			params.set("da_session", da.session);
		}
		if ($("#desk-assistant-panel").hasClass("is-widgets")) {
			params.set("da_view", "widgets");
		}
		const target = "/app/desk-assistant?" + params.toString();
		window.open(target, "_blank", "noopener");
	};

	da.set_rail_collapsed = function (collapsed) {
		const next = !!collapsed;
		const $panel = $("#desk-assistant-panel");
		if (!$panel.length) {
			return;
		}
		$panel.toggleClass("is-rail-collapsed", next);
		$panel
			.find(".da-rail-toggle")
			.attr("aria-expanded", next ? "false" : "true")
			.attr("title", next ? __("Show sidebar") : __("Hide sidebar"));
		try {
			window.localStorage.setItem(da.RAIL_STORAGE_KEY, next ? "1" : "0");
		} catch (e) {
			// ignore
		}
		setTimeout(function () {
			da.schedule_charts(true);
		}, 60);
	};

	da.toggle_rail = function () {
		const collapsed = $("#desk-assistant-panel").hasClass("is-rail-collapsed");
		da.set_rail_collapsed(!collapsed);
	};

	da.render_user_footer = function () {
		const user = (frappe.session && frappe.session.user) || "";
		const fullname =
			(frappe.session && frappe.session.user_fullname) ||
			(frappe.user_info && user && frappe.user_info(user) && frappe.user_info(user).fullname) ||
			user ||
			__("User");
		let avatar_html = "";
		if (typeof frappe.avatar === "function" && user) {
			avatar_html = frappe.avatar(user, "avatar-medium");
		} else {
			const initials = fullname
				.split(/\s+/)
				.slice(0, 2)
				.map(function (p) {
					return (p[0] || "").toUpperCase();
				})
				.join("") || "U";
			avatar_html = '<span class="da-user-avatar-fallback">' + da.escape_html(initials) + "</span>";
		}
		let subtitle = user && user !== fullname ? user : "";
		if (!subtitle) {
			const roles = (frappe.user_roles || []);
			if (roles.indexOf("System Manager") !== -1) {
				subtitle = __("System Manager");
			} else if (roles.indexOf("AI Assistant Manager") !== -1) {
				subtitle = __("AI Assistant Manager");
			} else {
				subtitle = __("ERP User");
			}
		}
		return (
			'<div class="da-rail-user" title="' +
			da.escape_html(fullname + (user && user !== fullname ? " (" + user + ")" : "")) +
			'">' +
			'<div class="da-rail-user-avatar">' +
			avatar_html +
			"</div>" +
			'<div class="da-rail-user-meta">' +
			'<div class="da-rail-user-name">' +
			da.escape_html(fullname) +
			"</div>" +
			'<div class="da-rail-user-email">' +
			da.escape_html(subtitle) +
			"</div>" +
			"</div>" +
			"</div>"
		);
	};

	da.set_fullscreen = function (on) {
		const next = !!on;
		da._is_fullscreen = next;
		const $panel = $("#desk-assistant-panel");
		if (!$panel.length) {
			return;
		}
		$panel.toggleClass("is-fullscreen", next);
		$("body").toggleClass("desk-assistant-fullscreen", next);
		const $btn = $panel.find(".da-fullscreen");
		$btn.attr("aria-pressed", next ? "true" : "false")
			.attr("title", next ? __("Exit full page (Esc)") : __("Open full page in new tab"))
			.html(next ? da.ICONS.compress : da.ICONS.expand);
		if (next) {
			if ($panel.hasClass("is-collapsed")) {
				da.apply_layout(da.clamp_width(da.current_width()), false);
			}
			// Restore saved sidebar collapsed state in full-page mode
			let rail_collapsed = false;
			try {
				rail_collapsed = window.localStorage.getItem(da.RAIL_STORAGE_KEY) === "1";
			} catch (e) {
				rail_collapsed = false;
			}
			$panel.toggleClass("is-rail-collapsed", rail_collapsed);
			$panel
				.find(".da-rail-toggle")
				.attr("aria-expanded", rail_collapsed ? "false" : "true")
				.attr("title", rail_collapsed ? __("Show sidebar") : __("Hide sidebar"));
			// Auto-load recent sessions for the left rail in full-page mode
			const $hist = $("#desk-assistant-history");
			if ($hist.length && typeof da.load_history_list === "function") {
				$hist.removeAttr("hidden");
				da.load_history_list();
			}
			da.sync_full_url();
		} else {
			$panel.removeClass("is-rail-collapsed");
			da.clear_full_url();
			// Restore history drawer to collapsed state when leaving full-page mode
			if (typeof da.hide_history === "function") {
				da.hide_history(true);
			}
		}
		// Re-mount charts at the new container width
		setTimeout(function () {
			da.schedule_charts(true);
		}, 60);
	};

	da.toggle_fullscreen = function () {
		if (!da._is_fullscreen) {
			da.open_fullscreen_tab();
			return;
		}
		da.set_fullscreen(false);
	};

	// ------------------------------------------------------------------
	// 7. Phase 2: Richer Screen Context (List & Report filters, Dashboard)
	// ------------------------------------------------------------------
	const _orig_get_context = da.get_context;
	da.get_context = function () {
		const ctx = _orig_get_context ? _orig_get_context.call(da) : { route: window.location.pathname, doctype: null, name: null };
		const route = (frappe.get_route && frappe.get_route()) || [];
		if (!Array.isArray(route) || !route.length) {
			return ctx;
		}
		const head = String(route[0] || "");
		if (head === "Form" && route[1] && route[2]) {
			ctx.view = "form";
		} else if (head === "List" && route[1]) {
			ctx.view = "list";
			ctx.doctype = route[1];
			try {
				const lv =
					(window.cur_list && cur_list.doctype === route[1] && cur_list) ||
					(frappe.views && frappe.views.list_view && frappe.views.list_view.doctype === route[1] && frappe.views.list_view);
				if (lv) {
					let raw = [];
					if (typeof lv.get_filters_for_args === "function") {
						raw = lv.get_filters_for_args() || [];
					} else if (lv.filter_area && typeof lv.filter_area.get === "function") {
						raw = (lv.filter_area.get() || []).map(function (f) {
							return Array.isArray(f) ? f.slice(0, 4) : f;
						});
					}
					if (Array.isArray(raw) && raw.length) {
						ctx.filters = raw.slice(0, 10);
					}
				}
			} catch (e) {
				// ignore list filter read errors
			}
		} else if (head === "query-report" && route[1]) {
			ctx.view = "report";
			ctx.report = route[1];
			try {
				if (frappe.query_report && typeof frappe.query_report.get_filter_values === "function") {
					const vals = frappe.query_report.get_filter_values(false) || {};
					if (vals && typeof vals === "object" && Object.keys(vals).length) {
						ctx.filters = vals;
					}
				}
			} catch (e) {
				// ignore report filter read errors
			}
		} else if (head === "dashboard-view" && route[1]) {
			ctx.view = "dashboard";
			ctx.dashboard = route[1];
		}
		return ctx;
	};

	const _orig_update_context = da.update_context;
	da.update_context = function () {
		if (_orig_update_context) {
			_orig_update_context.call(da);
		}
		const $el = $("#desk-assistant-context");
		if (!$el.length || $("#desk-assistant-panel").hasClass("is-settings") || $("#desk-assistant-panel").hasClass("is-history")) {
			return;
		}
		const ctx = da.get_context();
		if (ctx.view === "list" && ctx.doctype && da.SKIP_CONTEXT.indexOf(ctx.doctype) === -1) {
			const filters = Array.isArray(ctx.filters) ? ctx.filters : [];
			let label = __("This list: {0}", [ctx.doctype]);
			if (filters.length === 1 && Array.isArray(filters[0]) && filters[0].length >= 4) {
				label = __("This list: {0} · {1} {2} {3}", [
					ctx.doctype,
					String(filters[0][1] || ""),
					String(filters[0][2] || ""),
					String(filters[0][3] || ""),
				]);
			} else if (filters.length > 1) {
				label = __("This list: {0} ({1} filters)", [ctx.doctype, String(filters.length)]);
			}
			$el.addClass("is-visible").text(label).attr("title", label);
		} else if (ctx.view === "report" && ctx.report) {
			const count = ctx.filters && typeof ctx.filters === "object" ? Object.keys(ctx.filters).length : 0;
			const label = count
				? __("This report: {0} ({1} filters)", [ctx.report, String(count)])
				: __("This report: {0}", [ctx.report]);
			$el.addClass("is-visible").text(label).attr("title", label);
		} else if (ctx.view === "dashboard" && ctx.dashboard) {
			const label = __("This dashboard: {0}", [ctx.dashboard]);
			$el.addClass("is-visible").text(label).attr("title", label);
		}
	};

	da._ctx_sig = "";
	da.sync_context_if_changed = function () {
		const $panel = $("#desk-assistant-panel");
		if (!$panel.length || $panel.hasClass("is-collapsed")) {
			return;
		}
		const ctx = da.get_context();
		if (ctx.view !== "list" && ctx.view !== "report") {
			return;
		}
		let sig = "";
		try {
			sig = JSON.stringify([ctx.view, ctx.doctype, ctx.report, ctx.filters || null]);
		} catch (e) {
			return;
		}
		if (sig !== da._ctx_sig) {
			da._ctx_sig = sig;
			da.update_context();
		}
	};

	da.start_context_watcher = function () {
		if (da._ctx_watcher_started) {
			return;
		}
		da._ctx_watcher_started = true;
		let debounce = null;
		const schedule = function () {
			clearTimeout(debounce);
			debounce = setTimeout(da.sync_context_if_changed, 150);
		};
		// Instant reaction to List/Report filter bar & popover interactions
		$(document).on(
			"change.da_ctx click.da_ctx",
			".page-form, .filter-selector, .filter-popover, .filter-x-button, .list-row-col, .list-sidebar",
			schedule
		);
		// Lightweight fallback for programmatic filter changes (e.g. saved filters / report awesomplete)
		da._ctx_timer = setInterval(da.sync_context_if_changed, 1200);
	};

	// ------------------------------------------------------------------
	// 8. Phase 2: `/` Analytics Skill Picker
	// ------------------------------------------------------------------
	da._skills_cache = null;
	da._skills_loading = false;
	da._skill_active_idx = 0;

	da.load_skills = function (on_done) {
		if (Array.isArray(da._skills_cache)) {
			if (on_done) on_done(da._skills_cache);
			return;
		}
		if (da._skills_loading) {
			return;
		}
		da._skills_loading = true;
		frappe.call({
			method: "desk_assistant.api.skills.list_skills",
			callback: function (r) {
				da._skills_loading = false;
				da._skills_cache = Array.isArray(r.message) ? r.message : [];
				if (on_done) on_done(da._skills_cache);
			},
			error: function () {
				da._skills_loading = false;
				da._skills_cache = [];
				if (on_done) on_done([]);
			},
		});
	};

	da.hide_skill_picker = function () {
		const $pop = $("#da-skill-picker");
		if ($pop.length) {
			$pop.attr("hidden", true).empty();
		}
		da._skill_active_idx = 0;
	};

	da.render_skill_picker = function (query) {
		const $pop = $("#da-skill-picker");
		if (!$pop.length) {
			return;
		}
		const skills = Array.isArray(da._skills_cache) ? da._skills_cache : [];
		const q = String(query || "").trim().toLowerCase();
		const filtered = skills.filter(function (s) {
			if (!q) return true;
			return (
				String(s.slug || "").toLowerCase().includes(q) ||
				String(s.title || "").toLowerCase().includes(q) ||
				String(s.category || "").toLowerCase().includes(q) ||
				String(s.description || "").toLowerCase().includes(q)
			);
		});
		if (!filtered.length) {
			da.hide_skill_picker();
			return;
		}
		da._skill_filtered = filtered;
		if (da._skill_active_idx >= filtered.length) {
			da._skill_active_idx = 0;
		}
		let html = '<div class="da-skill-head">' + da.escape_html(__("Analytics Skills")) + "</div>";
		filtered.forEach(function (s, idx) {
			const cls = idx === da._skill_active_idx ? "da-skill-item is-active" : "da-skill-item";
			html +=
				'<button type="button" class="' +
				cls +
				'" data-da-skill-idx="' +
				idx +
				'" data-da-skill-slug="' +
				da.escape_html(s.slug) +
				'">' +
				'<span class="da-skill-row">' +
				'<span class="da-skill-slug">/' +
				da.escape_html(s.slug) +
				"</span>" +
				(s.category
					? '<span class="da-skill-cat">' + da.escape_html(s.category) + "</span>"
					: "") +
				"</span>" +
				'<span class="da-skill-title">' +
				da.escape_html(s.title) +
				"</span>" +
				(s.description
					? '<span class="da-skill-desc">' + da.escape_html(s.description) + "</span>"
					: "") +
				"</button>";
		});
		$pop.html(html).removeAttr("hidden");
	};

	da.pick_skill = function (slug, run_immediately) {
		const $input = $("#desk-assistant-input");
		if (!$input.length) {
			return;
		}
		$input.val("/" + slug + " ").trigger("focus");
		da.hide_skill_picker();
		if (run_immediately && !da._busy) {
			da.send();
		}
	};

	// ------------------------------------------------------------------
	// 9. Phase 3: Pinned Live Widgets & Shareable Read-Only Snapshots
	// ------------------------------------------------------------------
	const _orig_render_tool_drawer = da.render_tool_drawer;
	if (_orig_render_tool_drawer) {
		da.render_tool_drawer = function ($el, tools, opts) {
			if ($el && Array.isArray(tools) && tools.length) {
				$el.data("daTools", tools);
			}
			return _orig_render_tool_drawer.call(da, $el, tools, opts);
		};
	}

	const _orig_add_message_actions = da.add_message_actions;
	if (_orig_add_message_actions) {
		da.add_message_actions = function ($el, text, opts) {
			_orig_add_message_actions.call(da, $el, text, opts);
			const is_error = !!(opts && opts.is_error) || da.is_error_reply(text);
			if (is_error || !String(text || "").trim()) {
				return;
			}
			const $bar = $el.find("> .desk-assistant-actions");
			if (!$bar.length || $bar.find(".da-share-snapshot").length) {
				return;
			}
			const $share = $('<button type="button">')
				.addClass("da-icon-btn da-share-snapshot")
				.html(da.ICONS.share)
				.attr("title", __("Create shareable read-only snapshot"))
				.attr("aria-label", __("Share snapshot"))
				.on("click", function (e) {
					e.preventDefault();
					e.stopPropagation();
					da.share_message_snapshot($el, text);
				});
			$bar.append($share);
		};
	}

	da._format_tool_source_label = function (t) {
		const args = (t && t.args) || {};
		const dt = args.doctype || args.report || "";
		const parts = [__("Live") + ": " + t.tool];
		if (dt) parts.push(dt);
		if (args.group_by) parts.push(__("by {0}", [args.group_by]));
		else if (args.date_granularity) parts.push(__("by {0}", [args.date_granularity]));
		if (args.limit && t.tool === "query") parts.push("(limit " + args.limit + ")");
		return parts.join(" · ");
	};

	da.collect_live_tool_candidates = function (el, widget_type, visual_spec, title) {
		const $bubble = $(el).closest(".desk-assistant-bubble");
		const allowed = { aggregate: 1, run_report: 1, query: 1 };
		const seen = {};
		const all = [];

		const add_from = function ($b, turn_distance) {
			const list = ($b && $b.length && $b.data("daTools")) || [];
			list.forEach(function (t) {
				if (!t || !allowed[t.tool] || !t.args || !Object.keys(t.args).length || t.error) {
					return;
				}
				const args = t.args || {};
				const is_grouped_agg = t.tool === "aggregate" && !!(args.group_by || args.date_field);
				const is_scalar_agg = t.tool === "aggregate" && !is_grouped_agg;
				// Scalar 1-row aggregates never hydrate Chart/Table widgets cleanly
				if ((widget_type === "Chart" || widget_type === "Table") && is_scalar_agg) {
					return;
				}
				const sig = t.tool + ":" + JSON.stringify(args);
				if (seen[sig]) {
					return;
				}
				seen[sig] = true;
				all.push({
					tool_name: t.tool,
					tool_args: args,
					label: da._format_tool_source_label(t),
					turn_distance: turn_distance,
				});
			});
		};

		add_from($bubble, 0);
		if ($bubble.length) {
			const $prev = $bubble.prevAll(".desk-assistant-bubble.assistant");
			for (let i = 0; i < Math.min($prev.length, 3); i++) {
				add_from($prev.eq(i), i + 1);
			}
		}

		// Pick best pre-selected default (still editable by the user in the dialog!)
		const headers =
			visual_spec && Array.isArray(visual_spec.headers)
				? visual_spec.headers.map(function (h) {
						return String(h || "").toLowerCase();
					})
				: [];
		const hint_text = [
			String(title || ""),
			headers.join(" "),
			visual_spec && visual_spec.title ? String(visual_spec.title) : "",
		]
			.join(" ")
			.toLowerCase();

		const is_multi_series =
			widget_type === "Chart" &&
			visual_spec &&
			Array.isArray(visual_spec.datasets) &&
			visual_spec.datasets.length > 1;

		let best_idx = -1;
		let best_score = 0;
		if (widget_type !== "KPI") {
			all.forEach(function (c, idx) {
				const args = c.tool_args || {};
				const is_grouped_agg = c.tool_name === "aggregate" && !!(args.group_by || args.date_field);
				if (is_multi_series && c.tool_name === "aggregate") {
					const metrics = Array.isArray(args.metrics) ? args.metrics : [];
					if (metrics.length < 2) return;
				}
				let score = 0;
				if (widget_type === "Table") {
					if (c.tool_name === "query") score += headers.length >= 4 ? 75 : 40;
					else if (c.tool_name === "run_report") score += 45;
					else if (is_grouped_agg) score += headers.length <= 3 ? 45 : 15;
				} else if (widget_type === "Chart") {
					if (is_grouped_agg) score += 45;
					else if (c.tool_name === "run_report") score += 25;
					else if (c.tool_name === "query") score += 20;
				}
				const dt = String(args.doctype || args.report || "").toLowerCase();
				if (dt && hint_text.includes(dt)) score += 50;
				// Strongly prefer tools from the current bubble over earlier turns
				score -= c.turn_distance * 30;
				if (score > best_score) {
					best_score = score;
					best_idx = idx;
				}
			});
		}

		return { candidates: all, best_idx: best_idx };
	};

	da.pin_widget_from_el = function (el, widget_type, visual_spec, default_title) {
		const initial_title = String(default_title || __("Pinned Widget")).slice(0, 140);
		const info = da.collect_live_tool_candidates(el, widget_type, visual_spec, initial_title);
		const static_opt = __("Static snapshot (no live refresh)");
		const opt_map = {};
		const options = [];
		info.candidates.forEach(function (c, idx) {
			let lbl = c.label;
			if (opt_map[lbl]) {
				lbl = lbl + " #" + (idx + 1);
			}
			opt_map[lbl] = c;
			options.push(lbl);
		});
		options.push(static_opt);

		const default_source =
			info.best_idx >= 0 && options[info.best_idx] ? options[info.best_idx] : static_opt;

		const d = new frappe.ui.Dialog({
			title: __("Pin to Pinned Analytics"),
			fields: [
				{
					fieldname: "title",
					fieldtype: "Data",
					label: __("Widget Title"),
					reqd: 1,
					default: initial_title,
				},
				{
					fieldname: "source",
					fieldtype: "Select",
					label: __("Data Source"),
					options: options.join("\n"),
					default: default_source,
					description: __(
						"Choose a live ERP query for zero-token Refresh, or Static snapshot to freeze these numbers."
					),
				},
			],
			primary_action_label: __("Pin Widget"),
			primary_action: function (values) {
				const chosen = opt_map[values.source] || null;
				d.hide();
				frappe.call({
					method: "desk_assistant.api.widgets.save_widget",
					args: {
						title: String(values.title || initial_title).trim().slice(0, 140),
						widget_type: widget_type,
						visual_spec: JSON.stringify(visual_spec),
						tool_name: chosen ? chosen.tool_name : "",
						tool_args: chosen ? JSON.stringify(chosen.tool_args) : "",
					},
					callback: function (r) {
						if (r.message && r.message.name) {
							const note = r.message.has_live_query
								? __("Pinned '{0}' (live zero-token refresh enabled)", [r.message.title])
								: __("Pinned '{0}' (static snapshot)", [r.message.title]);
							frappe.show_alert({ message: note, indicator: "green" });
						}
					},
				});
			},
		});
		d.show();
	};

	da.share_message_snapshot = function ($el, text) {
		const prompt_hint = String(($el && $el.attr("data-prompt")) || da.session_title || "").trim();
		const title = (prompt_hint || __("Analytics Snapshot")).slice(0, 120);
		frappe.call({
			method: "desk_assistant.api.widgets.create_snapshot",
			args: {
				title: title,
				content: text,
				session: da.session || "",
			},
			callback: function (r) {
				if (!(r.message && r.message.desk_path)) {
					return;
				}
				const url = window.location.origin + r.message.desk_path;
				if (frappe.utils && frappe.utils.copy_to_clipboard) {
					frappe.utils.copy_to_clipboard(url);
				}
				frappe.show_alert({
					message:
						__("Snapshot saved & link copied: ") +
						'<a href="' +
						da.escape_html(r.message.desk_path) +
						'">' +
						da.escape_html(r.message.name) +
						"</a>",
					indicator: "green",
				});
			},
		});
	};

	da.toggle_widgets = function () {
		const $box = $("#desk-assistant-widgets");
		if (!$box.length) {
			return;
		}
		if ($box.is("[hidden]")) {
			da.show_widgets();
		} else {
			da.hide_widgets();
		}
	};

	da.sync_rail_active = function () {
		const $panel = $("#desk-assistant-panel");
		if (!$panel.length) return;
		const in_widgets = $panel.hasClass("is-widgets");
		const in_settings = $panel.hasClass("is-settings");
		$panel.find('.da-rail-btn[data-da-action="widgets"]').toggleClass("is-active", in_widgets);
		$panel.find('.da-rail-btn[data-da-action="settings"]').toggleClass("is-active", in_settings);
	};

	da.show_widgets = function () {
		if (typeof da.hide_settings === "function") da.hide_settings(true);
		if (typeof da.hide_history === "function" && !da._is_fullscreen) da.hide_history(true);
		const $panel = $("#desk-assistant-panel");
		$panel.addClass("is-widgets");
		$panel.find(".da-widgets-btn").attr("aria-pressed", "true");
		$("#desk-assistant-widgets").removeAttr("hidden");
		da.sync_rail_active();
		da.sync_full_url({ view: "widgets" });
		da.load_widgets_list();
	};

	da.hide_widgets = function () {
		const $panel = $("#desk-assistant-panel");
		$panel.removeClass("is-widgets");
		$panel.find(".da-widgets-btn").attr("aria-pressed", "false");
		$("#desk-assistant-widgets").attr("hidden", true);
		da.sync_rail_active();
		da.sync_full_url({ view: "" });
	};

	const _orig_show_settings = da.show_settings;
	if (_orig_show_settings) {
		da.show_settings = function () {
			const res = _orig_show_settings.apply(da, arguments);
			da.sync_rail_active();
			return res;
		};
	}

	const _orig_hide_settings = da.hide_settings;
	if (_orig_hide_settings) {
		da.hide_settings = function () {
			const res = _orig_hide_settings.apply(da, arguments);
			da.sync_rail_active();
			return res;
		};
	}

	da.render_saved_table_html = function (spec) {
		if (!spec || !Array.isArray(spec.headers) || !Array.isArray(spec.rows)) {
			return "";
		}
		let html = '<div class="desk-assistant-table-wrap"><table class="desk-assistant-table"><thead><tr>';
		spec.headers.forEach(function (h) {
			html += "<th>" + da.escape_html(h) + "</th>";
		});
		html += "</tr></thead><tbody>";
		spec.rows.forEach(function (row) {
			html += "<tr>";
			(row || []).forEach(function (cell) {
				html += "<td>" + da.escape_html(cell) + "</td>";
			});
			html += "</tr>";
		});
		html += "</tbody></table></div>";
		return html;
	};

	da.load_widgets_list = function () {
		const $list = $("#da-widgets-list");
		if (!$list.length) {
			return;
		}
		$list.html('<div class="da-widgets-empty">' + da.escape_html(__("Loading pinned widgets…")) + "</div>");
		frappe.call({
			method: "desk_assistant.api.widgets.list_widgets",
			callback: function (r) {
				const rows = Array.isArray(r.message) ? r.message : [];
				if (!rows.length) {
					$list.html(
						'<div class="da-widgets-empty">' +
							da.escape_html(__("No pinned widgets yet. Click the bookmark icon on any Chart, KPI card, or Table to pin it here.")) +
							"</div>"
					);
					return;
				}
				let html = "";
				rows.forEach(function (w) {
					let body = "";
					let is_wide = false;
					if (w.widget_type === "Chart" && w.visual_spec) {
						const spec = da.normalize_chart_spec(w.visual_spec);
						body = spec ? da.chart_placeholder(spec) : "";
					} else if (w.widget_type === "KPI" && w.visual_spec) {
						const kpi = da.normalize_kpi_spec(w.visual_spec);
						body = kpi ? da.render_kpi_block(kpi) : "";
						is_wide = !!(kpi && kpi.cards && kpi.cards.length >= 4);
					} else if (w.widget_type === "Table" && w.visual_spec) {
						body = da.render_saved_table_html(w.visual_spec);
						is_wide = Array.isArray(w.visual_spec.headers) && w.visual_spec.headers.length >= 4;
					}
					html +=
						'<div class="da-widget-item' +
						(is_wide ? " is-wide-widget" : "") +
						'" data-widget-name="' +
						da.escape_html(w.name) +
						'">' +
						'<div class="da-widget-item-head">' +
						'<div class="da-widget-item-title">' +
						da.escape_html(w.title) +
						"</div>" +
						'<div class="da-widget-item-actions">' +
						(w.widget_type === "Table"
							? '<button type="button" class="da-icon-btn da-widget-csv" title="' +
								da.escape_html(__("Export CSV")) +
								'">' +
								da.ICONS.download +
								"</button>"
							: "") +
						(w.has_live_query
							? '<button type="button" class="da-icon-btn da-widget-refresh" title="' +
								da.escape_html(__("Refresh live data (0 LLM tokens)")) +
								'">' +
								da.ICONS.refresh +
								"</button>"
							: "") +
						(w.is_owner
							? '<button type="button" class="da-icon-btn da-widget-del" title="' +
								da.escape_html(__("Unpin widget")) +
								'">' +
								da.ICONS.trash +
								"</button>"
							: "") +
						"</div>" +
						"</div>" +
						'<div class="da-widget-item-body">' +
						body +
						"</div>" +
						"</div>";
				});
				$list.html(html);
				setTimeout(function () {
					da.mount_charts($list, true);
				}, 40);
			},
		});
	};

	// ------------------------------------------------------------------
	// 10. Fast Recent-Chat Switching (Instant Cache + Loading State + Single Chart Pass)
	// ------------------------------------------------------------------
	da._session_cache = {};
	da._open_req_id = 0;

	const _orig_apply_session = da.apply_session;
	if (_orig_apply_session) {
		da.apply_session = function (data) {
			const payload = data || {};
			if (payload.session) {
				da._session_cache[payload.session] = payload;
			}
			// Suppress redundant per-bubble schedule_charts() during bulk restore; mount once at the end
			const _saved_sched = da.schedule_charts;
			da.schedule_charts = function () {};
			try {
				_orig_apply_session.call(da, payload);
			} finally {
				da.schedule_charts = _saved_sched;
			}
			da.schedule_charts(true);
			// Keep active item highlighted in full-page left rail & sync URL so refresh restores this chat
			if (payload.session) {
				da.sync_full_url({ session: payload.session });
				$("#da-history-list .da-history-item").each(function () {
					const $it = $(this);
					const is_cur = $it.attr("data-session-name") === payload.session;
					if ($it.attr("data-session-name")) {
						$it.toggleClass("is-active", is_cur);
					}
				});
			}
		};
	}

	// Ensure refresh in a ?da_full=1&da_session=... tab restores that exact session
	const _orig_session_from_route = da.session_from_route;
	da.session_from_route = function () {
		const from_query = da._url_params().get("da_session");
		if (from_query && from_query.trim()) {
			return from_query.trim();
		}
		return _orig_session_from_route ? _orig_session_from_route.call(da) : null;
	};

	const _orig_render_history_list = da.render_history_list;
	if (_orig_render_history_list) {
		da.render_history_list = function (rows) {
			_orig_render_history_list.call(da, rows);
			if (Array.isArray(rows)) {
				const $items = $("#da-history-list .da-history-item");
				rows.forEach(function (row, idx) {
					if (row && row.name && $items[idx]) {
						$items[idx].setAttribute("data-session-name", row.name);
					}
				});
			}
		};
	}

	const _orig_finish_stream = da.finish_stream_bubble;
	if (_orig_finish_stream) {
		da.finish_stream_bubble = function (text, opts) {
			if (da.session) {
				delete da._session_cache[da.session];
				da.sync_full_url({ session: da.session });
			}
			return _orig_finish_stream.call(da, text, opts);
		};
	}

	da.open_session = function (session_name) {
		const name = String(session_name || "").trim();
		if (!name) {
			da.open();
			return;
		}
		da.open();
		da.hide_widgets();
		if (typeof da.hide_settings === "function") da.hide_settings(true);
		if (!da._is_fullscreen && typeof da.hide_history === "function") {
			da.hide_history(true);
		}
		if (typeof da.stop === "function") da.stop();

		// Immediate visual feedback on left rail
		$("#da-history-list .da-history-item").each(function () {
			const sn = this.getAttribute("data-session-name");
			if (sn) {
				$(this).toggleClass("is-active", sn === name);
			}
		});

		const req_id = ++da._open_req_id;
		const cached = da._session_cache[name];
		if (cached) {
			da.apply_session(cached);
		} else {
			$("#desk-assistant-messages").html(
				'<div class="da-session-loading"><span class="da-tool-spinner"></span><span>' +
					da.escape_html(__("Loading chat…")) +
					"</span></div>"
			);
		}

		frappe.call({
			method: "desk_assistant.api.chat.resume_session",
			args: { session: name },
			callback: function (r) {
				if (req_id !== da._open_req_id) {
					return;
				}
				const fresh = r.message || {};
				// Skip re-rendering if cached payload already has identical message count & latest idx
				if (
					cached &&
					fresh.session === cached.session &&
					(fresh.messages || []).length === (cached.messages || []).length &&
					((fresh.messages || []).slice(-1)[0] || {}).idx ===
						((cached.messages || []).slice(-1)[0] || {}).idx
				) {
					da._session_cache[name] = fresh;
					return;
				}
				da.apply_session(fresh);
			},
			error: function () {
				if (req_id === da._open_req_id && !cached) {
					$("#desk-assistant-messages").html(da.empty_state_html());
				}
			},
		});
	};

	// ------------------------------------------------------------------
	// 11. Reliable Stop & Server-Side Stream Cancellation
	// ------------------------------------------------------------------
	da.cancel_server_stream = function () {
		try {
			fetch("/api/method/desk_assistant.api.chat.cancel_stream", {
				method: "POST",
				credentials: "same-origin",
				headers: {
					"X-Frappe-CSRF-Token": frappe.csrf_token || "",
					"X-Requested-With": "XMLHttpRequest",
				},
			}).catch(function () {});
		} catch (e) {
			// ignore
		}
	};

	const _orig_stop = da.stop;
	if (_orig_stop) {
		da.stop = function () {
			if (da._busy || da._abort) {
				da.cancel_server_stream();
			}
			return _orig_stop.apply(da, arguments);
		};
	}

	const _orig_add_actions_stop = da.add_message_actions;
	if (_orig_add_actions_stop) {
		da.add_message_actions = function ($el, text, opts) {
			_orig_add_actions_stop.call(da, $el, text, opts);
			const msg = String(text || "").toLowerCase();
			if (msg.indexOf("already in progress") !== -1) {
				const $bar = $el.find("> .desk-assistant-actions");
				if ($bar.length && !$bar.find(".da-force-cancel").length) {
					$('<button type="button" class="btn btn-default btn-xs da-force-cancel">')
						.text(__("Cancel stuck run & retry"))
						.on("click", function (e) {
							e.preventDefault();
							e.stopPropagation();
							da.cancel_server_stream();
							setTimeout(function () {
								if (typeof da.retry_bubble === "function") {
									da.retry_bubble($el);
								}
							}, 180);
						})
						.appendTo($bar);
				}
			}
			if (
				msg.indexOf("api key was rejected") !== -1 ||
				msg.indexOf("add your api key") !== -1 ||
				msg.indexOf("no api key") !== -1
			) {
				const $bar = $el.find("> .desk-assistant-actions");
				if ($bar.length && !$bar.find(".da-open-key-settings").length) {
					$('<button type="button" class="btn btn-default btn-xs da-force-cancel da-open-key-settings">')
						.text(__("Open AI Settings"))
						.on("click", function (e) {
							e.preventDefault();
							e.stopPropagation();
							da.hide_widgets();
							if (typeof da.show_settings === "function") {
								da.show_settings();
							}
						})
						.appendTo($bar);
					const using_personal =
						da._panel_defaults && da._panel_defaults.active_source === "user";
					if (using_personal) {
						$('<button type="button" class="btn btn-default btn-xs da-force-cancel da-use-site-default">')
							.text(__("Use Site default & retry"))
							.on("click", function (e) {
								e.preventDefault();
								e.stopPropagation();
								frappe.call({
									method: "desk_assistant.api.sidebar.save_llm_settings",
									args: { provider: "", llm_model: "", base_url: "" },
									callback: function (r) {
										if (typeof da.apply_panel_payload === "function") {
											da.apply_panel_payload(r.message || {});
										}
										if (typeof da.retry_bubble === "function") {
											da.retry_bubble($el);
										}
									},
								});
							})
							.appendTo($bar);
					}
				}
			}
		};
	}

	// Wrap inject & bind cleanly so we don't duplicate core DOM setup
	const _orig_inject = da.inject;
	da.inject = function (width, collapsed) {
		_orig_inject.call(da, width, collapsed);
		// Add hamburger sidebar toggle at left of header (visible in full-page mode)
		const $header = $("#desk-assistant-panel .desk-assistant-header");
		if ($header.length && !$header.find(".da-rail-toggle").length) {
			$header.prepend(
				'<button type="button" class="da-icon-btn da-rail-toggle" title="' +
					da.escape_html(__("Hide sidebar")) +
					'" aria-label="' +
					da.escape_html(__("Toggle sidebar")) +
					'" aria-expanded="true">' +
					da.ICONS.menu +
					"</button>"
			);
		}
		const $actions = $("#desk-assistant-panel .desk-assistant-header-actions");
		if ($actions.length && !$actions.find(".da-widgets-btn").length) {
			const $wbtn = $(
				'<button type="button" class="da-icon-btn da-widgets-btn" title="' +
					da.escape_html(__("Pinned widgets")) +
					'" aria-label="' +
					da.escape_html(__("Pinned widgets")) +
					'" aria-pressed="false">' +
					da.ICONS.pin +
					"</button>"
			);
			const $hist = $actions.find(".da-history");
			if ($hist.length) {
				$wbtn.insertAfter($hist);
			} else {
				$actions.prepend($wbtn);
			}
		}
		if ($actions.length && !$actions.find(".da-fullscreen").length) {
			const $fs = $(
				'<button type="button" class="da-icon-btn da-fullscreen" title="' +
					da.escape_html(__("Full-page analytics view")) +
					'" aria-label="' +
					da.escape_html(__("Full-page analytics view")) +
					'" aria-pressed="false">' +
					da.ICONS.expand +
					"</button>"
			);
			const $wide = $actions.find(".da-wide");
			if ($wide.length) {
				$fs.insertAfter($wide);
			} else {
				$actions.prepend($fs);
			}
		}
		if ($actions.length && !$actions.find(".da-more-wrap").length) {
			const $more = $(
				'<div class="da-more-wrap">' +
					'<button type="button" class="da-icon-btn da-more-btn" title="' +
					da.escape_html(__("More options")) +
					'" aria-label="' +
					da.escape_html(__("More options")) +
					'" aria-expanded="false">' +
					da.ICONS.more +
					"</button>" +
					'<div class="da-more-menu" hidden>' +
					'<button type="button" class="da-menu-item" data-da-action="history">' +
					'<span class="da-menu-ico">' +
					da.ICONS.history +
					'</span><span>' +
					da.escape_html(__("Recent chats")) +
					"</span></button>" +
					'<button type="button" class="da-menu-item" data-da-action="widgets">' +
					'<span class="da-menu-ico">' +
					da.ICONS.pin +
					'</span><span>' +
					da.escape_html(__("Pinned analytics")) +
					"</span></button>" +
					'<button type="button" class="da-menu-item" data-da-action="wide">' +
					'<span class="da-menu-ico">' +
					da.ICONS.wide +
					'</span><span>' +
					da.escape_html(__("Toggle wide sidebar")) +
					"</span></button>" +
					'<div class="da-menu-sep"></div>' +
					'<button type="button" class="da-menu-item" data-da-action="settings">' +
					'<span class="da-menu-ico">' +
					da.ICONS.settings +
					'</span><span>' +
					da.escape_html(__("AI settings")) +
					"</span></button>" +
					'<button type="button" class="da-menu-item" data-da-action="help">' +
					'<span class="da-menu-ico">' +
					da.ICONS.help +
					'</span><span>' +
					da.escape_html(__("Quick guide")) +
					"</span></button>" +
					"</div></div>"
			);
			const $collapse = $actions.find(".da-collapse");
			if ($collapse.length) {
				$more.insertBefore($collapse);
			} else {
				$actions.append($more);
			}
		}
		// Add Flow-style labeled navigation rail inside #desk-assistant-history (visible in full-page mode)
		const $hist_box = $("#desk-assistant-history");
		if ($hist_box.length && !$hist_box.find(".da-rail-nav").length) {
			$hist_box.prepend(
				'<div class="da-rail-nav">' +
					'<button type="button" class="da-rail-btn da-rail-new" data-da-action="new">' +
					'<span class="da-menu-ico">' +
					da.ICONS.plus +
					'</span><span>' +
					da.escape_html(__("New chat")) +
					"</span></button>" +
					'<button type="button" class="da-rail-btn" data-da-action="widgets">' +
					'<span class="da-menu-ico">' +
					da.ICONS.pin +
					'</span><span>' +
					da.escape_html(__("Pinned analytics")) +
					"</span></button>" +
					'<button type="button" class="da-rail-btn" data-da-action="settings">' +
					'<span class="da-menu-ico">' +
					da.ICONS.settings +
					'</span><span>' +
					da.escape_html(__("AI settings")) +
					"</span></button>" +
					'<button type="button" class="da-rail-btn" data-da-action="help">' +
					'<span class="da-menu-ico">' +
					da.ICONS.help +
					'</span><span>' +
					da.escape_html(__("Quick guide")) +
					"</span></button>" +
					"</div>"
			);
		}
		if ($hist_box.length && !$hist_box.find(".da-rail-user").length) {
			$hist_box.append(da.render_user_footer());
		}
		// Inject Settings header (title + Back to chat) so Settings never feels like a dead-end
		const $settings = $("#desk-assistant-settings");
		if ($settings.length && !$settings.find(".da-settings-head").length) {
			$settings.prepend(
				'<div class="da-settings-head">' +
					'<span class="da-settings-title">' +
					da.escape_html(__("AI Provider Settings")) +
					"</span>" +
					'<button type="button" class="btn btn-default btn-xs da-settings-close">' +
					da.escape_html(__("Back to chat")) +
					"</button>" +
					"</div>"
			);
		}
		// Inject Pinned Widgets drawer
		if (!$("#desk-assistant-widgets").length) {
			const $widgets = $(
				'<div class="desk-assistant-widgets" id="desk-assistant-widgets" hidden>' +
					'<div class="da-widgets-head">' +
					'<span class="da-widgets-heading">' +
					da.escape_html(__("Pinned Analytics")) +
					"</span>" +
					'<span class="da-widgets-head-actions">' +
					'<button type="button" class="btn btn-default btn-xs da-widgets-refresh-all">' +
					da.escape_html(__("Refresh all")) +
					"</button>" +
					'<button type="button" class="btn btn-default btn-xs da-widgets-close">' +
					da.escape_html(__("Back to chat")) +
					"</button>" +
					"</span>" +
					"</div>" +
					'<div class="da-widgets-list" id="da-widgets-list"></div>' +
					"</div>"
			);
			const $hist_panel = $("#desk-assistant-history");
			if ($hist_panel.length) {
				$widgets.insertAfter($hist_panel);
			}
		}
		// Inject Skill Picker popover & `/` button in composer
		const $composer = $("#desk-assistant-composer");
		if ($composer.length && !$("#da-skill-picker").length) {
			$composer.prepend('<div id="da-skill-picker" class="da-skill-picker" hidden></div>');
		}
		const $footer_actions = $composer.find(".desk-assistant-footer-actions");
		const $stop_btn = $footer_actions.find(".da-composer-stop");
		if ($stop_btn.length && !$stop_btn.find(".da-stop-label").length) {
			$stop_btn.append('<span class="da-stop-label">' + da.escape_html(__("Stop")) + "</span>");
		}
		if ($footer_actions.length && !$footer_actions.find(".da-open-skills").length) {
			const $skill_btn = $(
				'<button type="button" class="da-icon-btn da-open-skills" title="' +
					da.escape_html(__("Analytics skills (/)")) +
					'" aria-label="' +
					da.escape_html(__("Analytics skills")) +
					'">' +
					da.ICONS.slash +
					"</button>"
			);
			const $attach = $footer_actions.find(".da-attach-image");
			if ($attach.length) {
				$skill_btn.insertAfter($attach);
			} else {
				$footer_actions.prepend($skill_btn);
			}
		}
		da.load_skills();
	};

	const _orig_bind = da.bind;
	da.bind = function () {
		_orig_bind.call(da);
		const $panel = $("#desk-assistant-panel");

		$panel.on("click", ".da-fullscreen", function (e) {
			e.preventDefault();
			da.toggle_fullscreen();
		});

		$panel.on("click", ".da-rail-toggle", function (e) {
			e.preventDefault();
			da.toggle_rail();
		});

		// `⋯` More menu dropdown & Fullscreen left-rail navigation actions
		const run_nav_action = function (action) {
			$panel.find(".da-more-menu").attr("hidden", true);
			$panel.find(".da-more-btn").attr("aria-expanded", "false");
			if (action === "new") {
				da.hide_widgets();
				if (typeof da.hide_settings === "function") da.hide_settings(true);
				if (typeof da.start_new_chat === "function") da.start_new_chat();
			} else if (action === "history") {
				da.hide_widgets();
				if (typeof da.toggle_history === "function") da.toggle_history();
			} else if (action === "widgets") {
				da.toggle_widgets();
			} else if (action === "wide") {
				$panel.find(".da-wide").trigger("click");
			} else if (action === "settings") {
				da.hide_widgets();
				if (typeof da.toggle_settings === "function") da.toggle_settings();
			} else if (action === "help") {
				if (typeof da.show_tutorial === "function") da.show_tutorial(true);
			}
		};

		$panel.on("click", ".da-more-btn", function (e) {
			e.preventDefault();
			e.stopPropagation();
			const $menu = $panel.find(".da-more-menu");
			const open = $menu.is("[hidden]");
			$menu.attr("hidden", !open);
			$(this).attr("aria-expanded", open ? "true" : "false");
		});

		$panel.on("click", ".da-menu-item, .da-rail-btn", function (e) {
			e.preventDefault();
			e.stopPropagation();
			run_nav_action($(this).attr("data-da-action"));
		});

		if (!da._more_outside_bound) {
			da._more_outside_bound = true;
			$(document).on("click.da_more_close", function (e) {
				if (!$(e.target).closest(".da-more-wrap").length) {
					$("#desk-assistant-panel .da-more-menu").attr("hidden", true);
					$("#desk-assistant-panel .da-more-btn").attr("aria-expanded", "false");
				}
			});
		}

		// Clicking the model pill opens/toggles settings directly (Flow-style)
		$panel.on("click", ".desk-assistant-meta", function (e) {
			e.preventDefault();
			if (typeof da.toggle_settings === "function") {
				da.toggle_settings();
			}
		});
		$panel.on("click", ".da-settings-close", function (e) {
			e.preventDefault();
			if (typeof da.hide_settings === "function") {
				da.hide_settings();
			}
		});
		// Close pinned drawer if user opens settings or starts a new chat
		$panel.find(".da-settings, .da-clear, .da-history-new").on("click", function () {
			da.hide_widgets();
		});

		// Pinned Widgets drawer actions
		$panel.on("click", ".da-widgets-btn", function (e) {
			e.preventDefault();
			da.toggle_widgets();
		});
		$panel.on("click", ".da-widgets-close", function (e) {
			e.preventDefault();
			da.hide_widgets();
		});
		$panel.on("click", ".da-widgets-refresh-all", function (e) {
			e.preventDefault();
			const names = [];
			$("#da-widgets-list .da-widget-item").each(function () {
				if ($(this).find(".da-widget-refresh").length) {
					const n = this.getAttribute("data-widget-name");
					if (n) names.push(n);
				}
			});
			if (!names.length) {
				frappe.show_alert({ message: __("No live widgets to refresh"), indicator: "blue" });
				return;
			}
			const $btn = $(this).prop("disabled", true);
			let done = 0;
			let ok_count = 0;
			names.forEach(function (name) {
				frappe.call({
					method: "desk_assistant.api.widgets.refresh_widget",
					args: { name: name },
					callback: function (r) {
						if (r.message && r.message.ok) ok_count += 1;
					},
					always: function () {
						done += 1;
						if (done === names.length) {
							$btn.prop("disabled", false);
							frappe.show_alert({
								message: __("Refreshed {0} widget(s)", [String(ok_count)]),
								indicator: ok_count ? "green" : "orange",
							});
							da.load_widgets_list();
						}
					},
				});
			});
		});
		$panel.on("click", ".da-widget-refresh", function (e) {
			e.preventDefault();
			const $btn = $(this);
			const name = $btn.closest(".da-widget-item").attr("data-widget-name");
			if (!name) return;
			$btn.prop("disabled", true);
			frappe.call({
				method: "desk_assistant.api.widgets.refresh_widget",
				args: { name: name },
				callback: function (r) {
					$btn.prop("disabled", false);
					if (r.message && r.message.ok) {
						frappe.show_alert({ message: __("Refreshed live data"), indicator: "green" });
						da.load_widgets_list();
					} else {
						frappe.show_alert({
							message: (r.message && r.message.message) || __("Could not refresh widget"),
							indicator: "orange",
						});
					}
				},
				error: function () {
					$btn.prop("disabled", false);
				},
			});
		});
		$panel.on("click", ".da-widget-del", function (e) {
			e.preventDefault();
			const name = $(this).closest(".da-widget-item").attr("data-widget-name");
			if (!name) return;
			frappe.call({
				method: "desk_assistant.api.widgets.delete_widget",
				args: { name: name },
				callback: function () {
					da.load_widgets_list();
				},
			});
		});
		$panel.on("click", ".da-widget-csv", function (e) {
			e.preventDefault();
			const table = $(this).closest(".da-widget-item").find("table")[0];
			if (table) {
				da.download_table_csv(table);
			}
		});

		// Skill picker button in composer
		$panel.on("click", ".da-open-skills", function (e) {
			e.preventDefault();
			const $pop = $("#da-skill-picker");
			if ($pop.length && !$pop.is("[hidden]")) {
				da.hide_skill_picker();
				return;
			}
			da.load_skills(function () {
				da.render_skill_picker("");
			});
		});

		$panel.on("click", ".da-skill-item", function (e) {
			e.preventDefault();
			const slug = $(this).attr("data-da-skill-slug");
			if (slug) {
				da.pick_skill(slug, false);
			}
		});

		// `/` trigger, live filter context refresh on focus, and keyboard navigation on composer input
		$("#desk-assistant-input")
			.on("focus.da_ctx", function () {
				if (typeof da.update_context === "function") {
					da.update_context();
				}
			})
			.on("input.da_skills", function () {
				const val = String($(this).val() || "");
				const m = val.match(/^\/([a-z0-9-]*)$/i);
				if (m) {
					da.load_skills(function () {
						da.render_skill_picker(m[1]);
					});
				} else {
					da.hide_skill_picker();
				}
			})
			.on("keydown.da_skills", function (e) {
				const $pop = $("#da-skill-picker");
				if (!$pop.length || $pop.is("[hidden]")) {
					return;
				}
				const list = da._skill_filtered || [];
				if (!list.length) {
					return;
				}
				if (e.key === "ArrowDown") {
					e.preventDefault();
					e.stopImmediatePropagation();
					da._skill_active_idx = (da._skill_active_idx + 1) % list.length;
					da.render_skill_picker(String($(this).val() || "").replace(/^\//, ""));
				} else if (e.key === "ArrowUp") {
					e.preventDefault();
					e.stopImmediatePropagation();
					da._skill_active_idx = (da._skill_active_idx - 1 + list.length) % list.length;
					da.render_skill_picker(String($(this).val() || "").replace(/^\//, ""));
				} else if (e.key === "Enter" || e.key === "Tab") {
					e.preventDefault();
					e.stopImmediatePropagation();
					const chosen = list[da._skill_active_idx] || list[0];
					if (chosen) {
						da.pick_skill(chosen.slug, false);
					}
				} else if (e.key === "Escape") {
					e.preventDefault();
					e.stopImmediatePropagation();
					da.hide_skill_picker();
				}
			});

		// Collapse exits fullscreen first
		$panel.find(".da-collapse").on("click", function () {
			if (da._is_fullscreen) {
				da.set_fullscreen(false);
			}
		});

		// Delegated handlers inside messages: CSV export, Pin KPI/Table, sortable headers, KPI Desk links
		$("#desk-assistant-messages")
			.on("click", ".da-pin-kpi", function (e) {
				e.preventDefault();
				const $wrap = $(this).closest(".da-kpi-wrap");
				try {
					const spec = JSON.parse(decodeURIComponent($wrap.attr("data-kpi-spec") || ""));
					da.pin_widget_from_el($wrap[0], "KPI", spec, spec.title || __("Pinned KPIs"));
				} catch (err) {
					// ignore
				}
			})
			.on("click", ".da-pin-table", function (e) {
				e.preventDefault();
				const $card = $(this).closest(".da-table-card");
				const table = $card.find("table")[0];
				if (!table) return;
				const headers = [];
				const rows = [];
				table.querySelectorAll("thead th").forEach(function (th) {
					headers.push((th.textContent || "").replace(/[▲▼↕]\s*$/, "").trim());
				});
				table.querySelectorAll("tbody tr").forEach(function (tr) {
					const r = [];
					tr.querySelectorAll("td").forEach(function (td) {
						r.push((td.textContent || "").trim());
					});
					if (r.length) rows.push(r);
				});
				da.pin_widget_from_el(
					$card[0],
					"Table",
					{ headers: headers, rows: rows.slice(0, 50) },
					headers[0] ? headers[0] + " " + __("Table") : __("Pinned Table")
				);
			})
			.on("click", ".da-table-csv:not(.da-pin-table)", function (e) {
				e.preventDefault();
				const table = $(this).closest(".da-table-card").find("table")[0];
				da.download_table_csv(table);
			})
			.on("click", "th.da-sortable", function (e) {
				e.preventDefault();
				const $th = $(this);
				const table = $th.closest("table")[0];
				const col = parseInt($th.attr("data-da-col"), 10);
				const is_num = $th.attr("data-da-num") === "1";
				if (!Number.isNaN(col)) {
					da.sort_table_by_col(table, col, is_num);
				}
			})
			.on("click", "a.da-kpi-card[data-da-desk-href]", function (e) {
				if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) {
					return;
				}
				e.preventDefault();
				const href = $(this).attr("data-da-desk-href");
				if (href && typeof da.open_desk_path === "function") {
					if (da._is_fullscreen) {
						da.set_fullscreen(false);
					}
					da.open_desk_path(href);
				}
			});

		// Escape key exits full-page mode
		if (!da._fs_esc_bound) {
			da._fs_esc_bound = true;
			$(document).on("keydown.da_fullscreen", function (e) {
				if (e.key === "Escape" && da._is_fullscreen) {
					da.set_fullscreen(false);
				}
			});
		}

		// Live-watch List/Report filter changes so top context chip updates without page refresh
		da.start_context_watcher();

		// Auto-enter Full-Page mode when opened in a dedicated tab (?da_full=1&da_session=...)
		if (da._is_full_tab_url()) {
			setTimeout(function () {
				da.set_fullscreen(true);
				if (da._url_params().get("da_view") === "widgets") {
					da.show_widgets();
				}
			}, 30);
		}
	};
})();
