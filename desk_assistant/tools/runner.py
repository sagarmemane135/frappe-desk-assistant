# Copyright (c) 2026, Desk Assistant and contributors
# For license information, please see license.txt

import hashlib
import json

import frappe

from desk_assistant.permissions import user_can_use_assistant
from desk_assistant.tools import aggregate, discover, get_doc, get_me, get_meta, query, report, search, workflow

MAX_RESULT_CHARS = 16000
TOOL_CACHE_SECONDS = 30
CACHEABLE_TOOLS = frozenset({"discover", "aggregate", "query", "run_report", "get_meta", "search", "workflow_info"})

SCHEMAS = [
	{
		"name": "discover",
		"description": (
			"Find readable DocTypes and permitted Reports by keyword, module, or ref_doctype. "
			"Use first when unsure of the exact DocType or Report name (e.g. 'student', 'fee', 'payroll', 'invoice')."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"query": {"type": "string", "description": "Keyword(s) to search in DocType/Report names."},
				"kind": {"type": "string", "enum": ["all", "doctype", "report"]},
				"module": {"type": "string", "description": "Optional module filter (e.g. Accounts, Education, HR)."},
				"ref_doctype": {"type": "string", "description": "Optional reference DocType when searching reports."},
				"limit": {"type": "integer"},
			},
		},
	},
	{
		"name": "get_meta",
		"description": (
			"Field names, types, Link targets, and child Table DocTypes for a DocType. "
			"Pass search='<keyword>' to locate specific or custom fields on large DocTypes."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"doctype": {"type": "string"},
				"search": {"type": "string", "description": "Optional substring filter on fieldname, label, or options."},
			},
			"required": ["doctype"],
		},
	},
	{
		"name": "search",
		"description": "Find documents by a short text, then use query or get_doc with the exact name.",
		"parameters": {
			"type": "object",
			"properties": {
				"doctype": {"type": "string"},
				"txt": {"type": "string"},
				"limit": {"type": "integer"},
			},
			"required": ["doctype", "txt"],
		},
	},
	{
		"name": "aggregate",
		"description": (
			"Exact permission-safe counts, sums, averages, min/max, distinct counts, group-bys, time-series trends "
			"(year/quarter/month/day), child-table rollups (via parent_doctype + parent_filters), and period-over-period "
			"comparisons (compare_period='previous_period' or 'previous_year' when a date 'between' filter is set). "
			"Prefer aggregate over query whenever answering 'how many', 'total', 'breakdown by X', 'top N by amount', "
			"YoY/MoM deltas, or building bar/line/pie chart data."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"doctype": {"type": "string"},
				"parent_doctype": {
					"type": "string",
					"description": "Optional parent DocType when aggregating a child table (e.g. doctype='Sales Invoice Item', parent_doctype='Sales Invoice').",
				},
				"parent_filters": {
					"type": "array",
					"description": "Optional filters applied to parent_doctype when aggregating a child table (e.g. [['docstatus','=','1'], ['posting_date','between',['2025-07-01','2026-06-30']]]).",
					"items": {"type": "array", "items": {"type": "string"}},
				},
				"compare_period": {
					"type": "string",
					"enum": ["previous_period", "previous_year"],
					"description": "Optional period-over-period comparison when a date 'between' filter is present; returns previous_rows and exact deltas/delta_pct.",
				},
				"metrics": {
					"type": "array",
					"description": (
						'Aggregations to compute, e.g. [{"op": "count", "alias": "total"}] or '
						'[{"op": "sum", "field": "grand_total", "alias": "revenue"}]. Defaults to count.'
					),
					"items": {
						"type": "object",
						"properties": {
							"op": {
								"type": "string",
								"enum": ["count", "sum", "avg", "min", "max", "count_distinct"],
							},
							"field": {"type": "string"},
							"alias": {"type": "string"},
						},
						"required": ["op"],
					},
				},
				"group_by": {
					"type": "string",
					"description": "Optional field name (or comma-separated fields) to group by, e.g. 'company' or 'company, status'.",
				},
				"date_field": {
					"type": "string",
					"description": "Optional Date/Datetime field for time-series bucketing (e.g. posting_date, creation).",
				},
				"date_granularity": {
					"type": "string",
					"enum": ["year", "quarter", "month", "day"],
				},
				"filters": {
					"type": "array",
					"description": 'Frappe filters, e.g. [["docstatus", "=", "1"], ["posting_date", "between", ["2025-01-01", "2025-12-31"]]]',
					"items": {"type": "array", "items": {"type": "string"}},
				},
				"or_filters": {
					"type": "array",
					"items": {"type": "array", "items": {"type": "string"}},
				},
				"order_by": {"type": "string", "description": "Order by a metric alias or group field, e.g. 'total desc' or 'month asc'."},
				"limit": {"type": "integer"},
			},
			"required": ["doctype"],
		},
	},
	{
		"name": "query",
		"description": (
			"List or rank documents with Desk filters (same engine as list views). "
			"Use posting_date between for a calendar year, e.g. [\"2023-01-01\", \"2023-12-31\"]. "
			"Submitted transactions use docstatus=1. Link columns look like customer.customer_name. "
			"Supports aggregates with aliases (e.g. 'count(name) as total') and start offset for pagination. "
			"For exact counts/sums/breakdowns/trends, prefer the aggregate tool. "
			"Who holds a role: query Has Role with role and parenttype User (parent is the user)."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"doctype": {"type": "string"},
				"fields": {"type": "array", "items": {"type": "string"}},
				"filters": {
					"type": "array",
					"description": (
						'Frappe filters, e.g. [["posting_date", "between", ["2023-01-01", "2023-12-31"]], '
						'["docstatus", "=", "1"]]'
					),
					"items": {
						"type": "array",
						"description": "One filter: [field, operator, value]. For between, value is [from, to].",
						"items": {"type": "string"},
					},
				},
				"or_filters": {
					"type": "array",
					"description": "Same shape as filters; any one may match.",
					"items": {
						"type": "array",
						"description": "One filter: [field, operator, value].",
						"items": {"type": "string"},
					},
				},
				"group_by": {"type": "string"},
				"order_by": {"type": "string"},
				"start": {"type": "integer", "description": "Pagination offset (0-based)."},
				"limit": {"type": "integer"},
			},
			"required": ["doctype"],
		},
	},
	{
		"name": "get_doc",
		"description": (
			"Load one document (or a Single DocType without name) the user can read. "
			"Pass optional fields list on huge documents to fetch only specific fields or child tables."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"doctype": {"type": "string"},
				"name": {"type": "string", "description": "Document name (optional for Single DocTypes)."},
				"fields": {"type": "array", "items": {"type": "string"}},
			},
			"required": ["doctype"],
		},
	},
	{
		"name": "get_me",
		"description": (
			"The signed-in Desk user: name, email, type, and roles. "
			"Use for 'who am I', 'my details', or 'my roles'. "
			"To list other users or who holds a role, query User or Has Role when this session can read them."
		),
		"parameters": {"type": "object", "properties": {}},
	},
	{
		"name": "run_report",
		"description": (
			"Run any permitted Query or Script Report (P&L, Trial Balance, General Ledger, stock, or custom app reports). "
			"Call discover(kind='report') if unsure of the exact report name. "
			"Profit and Loss / Balance Sheet filters: company, filter_based_on "
			"('Fiscal Year' or 'Date Range'), from_fiscal_year and to_fiscal_year "
			"or period_start_date and period_end_date, periodicity Yearly. "
			"Trial Balance: company, fiscal_year, from_date, to_date. "
			"General Ledger: company, from_date, to_date. "
			"If a report fails, read filters_used, expected_filters, and hint, fix keys, and retry."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"report": {"type": "string"},
				"filters": {"type": "object"},
			},
			"required": ["report"],
		},
	},
	{
		"name": "workflow_info",
		"description": (
			"Read-only Frappe Workflow awareness. Use mode='pending_approvals' to find documents awaiting the signed-in "
			"user's workflow action (with counts by DocType/state and document links), mode='overview' to list active "
			"workflows on the site, mode='schema' (with doctype) for workflow states/transitions/roles, or "
			"mode='document' (with doctype + name) for a specific record's current state and next allowed actions."
		),
		"parameters": {
			"type": "object",
			"properties": {
				"mode": {
					"type": "string",
					"enum": ["overview", "pending_approvals", "schema", "document"],
				},
				"doctype": {"type": "string", "description": "Optional DocType filter (required for schema/document)."},
				"name": {"type": "string", "description": "Document name (required for mode='document')."},
				"limit": {"type": "integer", "description": "Max pending documents to return."},
			},
		},
	},
]

HANDLERS = {
	"discover": discover.run,
	"get_meta": get_meta.run,
	"search": search.run,
	"aggregate": aggregate.run,
	"query": query.run,
	"get_doc": get_doc.run,
	"get_me": get_me.run,
	"run_report": report.run,
	"workflow_info": workflow.run,
}


def run_tool(name: str, arguments) -> dict:
	if not user_can_use_assistant():
		return {"error": "not_enabled"}
	handler = HANDLERS.get(name)
	if not handler:
		return {"error": "unknown_tool", "name": name}
	args = _parse_args(arguments)
	cache_key = _tool_cache_key(name, args)
	if cache_key:
		cached = frappe.cache.get_value(cache_key)
		if isinstance(cached, dict):
			return cached
	try:
		result = handler(args)
	except Exception as exc:
		frappe.clear_messages()
		return {"error": "tool_failed", "name": name, "message": str(exc)[:240]}
	# Caught PermissionError still queues a Desk modal via _server_messages.
	frappe.clear_messages()
	capped = _cap(result if isinstance(result, dict) else {"result": result})
	if cache_key and not capped.get("error"):
		frappe.cache.set_value(cache_key, capped, expires_in_sec=TOOL_CACHE_SECONDS)
	return capped


def _tool_cache_key(name: str, args: dict) -> str:
	if name not in CACHEABLE_TOOLS or getattr(frappe.flags, "in_test", False):
		return ""
	user = frappe.session.user or ""
	if not user:
		return ""
	raw = json.dumps({"u": user, "t": name, "a": args}, sort_keys=True, default=str)
	digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
	return f"desk_assistant:tool:{digest}"


def _parse_args(arguments) -> dict:
	if isinstance(arguments, dict):
		return arguments
	if isinstance(arguments, str) and arguments.strip():
		try:
			data = json.loads(arguments)
		except json.JSONDecodeError:
			return {}
		return data if isinstance(data, dict) else {}
	return {}


def _compact_json(obj) -> str:
	return json.dumps(obj, default=str, separators=(",", ":"), ensure_ascii=False)


def _strip_empty_row_keys(rows: list) -> list:
	cleaned = []
	for row in rows:
		if isinstance(row, dict):
			cleaned.append({k: v for k, v in row.items() if v not in (None, "")})
		else:
			cleaned.append(row)
	return cleaned


def _cap(payload: dict) -> dict:
	raw = _compact_json(payload)
	if len(raw) <= MAX_RESULT_CHARS:
		return payload
	if isinstance(payload.get("rows"), list):
		# First strip None/empty fields from rows — often shrinks wide tables by 30-50% without dropping any rows
		stripped = dict(payload)
		stripped["rows"] = _strip_empty_row_keys(payload["rows"])
		if len(_compact_json(stripped)) <= MAX_RESULT_CHARS:
			return stripped
		for cap_n in (25, 15, 10, 5):
			slim = dict(stripped)
			slim["rows"] = stripped["rows"][:cap_n]
			slim["truncated"] = True
			slim["note"] = "Result truncated to fit context."
			if len(_compact_json(slim)) <= MAX_RESULT_CHARS:
				return slim
	if isinstance(payload.get("fields"), list):
		for cap_n in (80, 40):
			slim = dict(payload)
			slim["fields"] = payload["fields"][:cap_n]
			slim["truncated"] = True
			slim["note"] = "Field list truncated. Pass search='<keyword>' to locate other fields."
			if len(_compact_json(slim)) <= MAX_RESULT_CHARS:
				return slim
	if isinstance(payload.get("doc"), dict):
		slim = dict(payload)
		doc = {}
		for k, v in payload["doc"].items():
			if isinstance(v, list):
				doc[k] = v[:5]
				if len(v) > 5:
					doc[f"_{k}_total"] = len(v)
					doc[f"_{k}_truncated"] = True
			elif isinstance(v, str) and len(v) > 400:
				doc[k] = v[:400] + "…"
			else:
				doc[k] = v
		slim["doc"] = doc
		slim["truncated"] = True
		slim["note"] = "Large fields/tables trimmed. Pass fields=[...] to inspect specific fields."
		if len(json.dumps(slim, default=str)) <= MAX_RESULT_CHARS:
			return slim
	return {"error": "too_large", "message": "Tool result was too large."}
