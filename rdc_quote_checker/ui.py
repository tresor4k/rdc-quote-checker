"""tkinter/ttk user interface. All wording is English, all logic lives elsewhere."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional

from . import APP_NAME, __version__
from .data import DataError, DataStore, check_for_update, user_data_dir
from .logic import (
    ATTRIBUTION,
    DISCLAIMER,
    DOI,
    LICENSE,
    LineResult,
    QuoteError,
    QuoteLine,
    cash_vs_medicaid_ratio,
    evaluate_line,
    format_money,
    format_pct,
    medicaid_state_summary,
    parse_price,
    parse_quantity,
    quote_to_csv,
    quote_to_report,
    summarize_quote,
)

PAD = 8


class QuoteCheckerApp:
    """Builds the whole interface inside an existing tk widget."""

    def __init__(self, master: tk.Misc, store: Optional[DataStore] = None) -> None:
        self.master = master
        self.store = store if store is not None else DataStore()
        self.results: List[LineResult] = []

        self.procedure_labels = {
            "%s (%s)" % (p["label"], p["slug"]): p["slug"] for p in self.store.procedures()
        }
        self.state_labels = {
            "%s (%s)" % (s["state"], s["code"]): s["code"] for s in self.store.states()
        }
        self.medicaid_labels = self.store.medicaid_labels()

        if isinstance(master, (tk.Tk, tk.Toplevel)):
            master.title("%s %s" % (APP_NAME, __version__))
            master.geometry("1020x680")
            master.minsize(880, 560)

        self.notebook = ttk.Notebook(master)
        self.notebook.pack(fill="both", expand=True, padx=PAD, pady=(PAD, 0))
        self._build_quote_tab()
        self._build_medicaid_tab()
        self._build_state_tab()
        self._build_about_tab()

        status = ttk.Label(
            master,
            text="%s  |  Data edition %s  |  %s"
            % (DISCLAIMER, self.store.edition(), ATTRIBUTION),
            anchor="w",
            padding=(PAD, 4),
        )
        status.pack(fill="x", side="bottom")

    # ------------------------------------------------------------------ quote
    def _build_quote_tab(self) -> None:
        frame = ttk.Frame(self.notebook, padding=PAD)
        self.notebook.add(frame, text="Quote")

        entry = ttk.LabelFrame(frame, text="Add a quote line", padding=PAD)
        entry.pack(fill="x")

        ttk.Label(entry, text="Procedure").grid(row=0, column=0, sticky="w")
        self.proc_var = tk.StringVar()
        proc_box = ttk.Combobox(
            entry,
            textvariable=self.proc_var,
            values=sorted(self.procedure_labels),
            state="readonly",
            width=42,
        )
        proc_box.grid(row=1, column=0, padx=(0, PAD), sticky="w")

        ttk.Label(entry, text="State").grid(row=0, column=1, sticky="w")
        self.state_var = tk.StringVar()
        state_box = ttk.Combobox(
            entry,
            textvariable=self.state_var,
            values=sorted(self.state_labels),
            state="readonly",
            width=26,
        )
        state_box.grid(row=1, column=1, padx=(0, PAD), sticky="w")

        ttk.Label(entry, text="Qty").grid(row=0, column=2, sticky="w")
        self.qty_var = tk.StringVar(value="1")
        ttk.Spinbox(entry, from_=1, to=99, textvariable=self.qty_var, width=5).grid(
            row=1, column=2, padx=(0, PAD), sticky="w"
        )

        ttk.Label(entry, text="Quoted price (USD, per unit)").grid(
            row=0, column=3, sticky="w"
        )
        self.price_var = tk.StringVar()
        ttk.Entry(entry, textvariable=self.price_var, width=14).grid(
            row=1, column=3, padx=(0, PAD), sticky="w"
        )

        ttk.Button(entry, text="Add line", command=self.add_line).grid(
            row=1, column=4, sticky="w"
        )

        columns = (
            "procedure",
            "state",
            "qty",
            "price",
            "low",
            "avg",
            "high",
            "verdict",
            "diff",
            "pct",
            "basis",
            "conf",
        )
        headings = (
            "Procedure",
            "State",
            "Qty",
            "Quoted",
            "Low",
            "Average",
            "High",
            "Verdict",
            "Diff vs avg",
            "%",
            "Basis",
            "Conf.",
        )
        self.tree = ttk.Treeview(frame, columns=columns, show="headings", height=14)
        for col, head in zip(columns, headings):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=110 if col in ("procedure", "verdict") else 78,
                             anchor="w" if col in ("procedure", "verdict", "basis") else "e")
        self.tree.pack(fill="both", expand=True, pady=(PAD, 0))

        self.totals_var = tk.StringVar(value="No line yet.")
        ttk.Label(frame, textvariable=self.totals_var, padding=(0, PAD)).pack(
            anchor="w"
        )

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Remove selected", command=self.remove_selected).pack(
            side="left"
        )
        ttk.Button(buttons, text="Clear quote", command=self.clear_quote).pack(
            side="left", padx=PAD
        )
        ttk.Button(buttons, text="Export CSV", command=self.export_csv).pack(
            side="left"
        )
        ttk.Button(
            buttons, text="Export printable report", command=self.export_report
        ).pack(side="left", padx=PAD)

    def add_line(self) -> None:
        """Validate the entry row, evaluate it and append it to the quote."""
        try:
            slug = self.procedure_labels.get(self.proc_var.get())
            state_code = self.state_labels.get(self.state_var.get())
            if not slug or not state_code:
                raise QuoteError("select a procedure and a state")
            line = QuoteLine(
                procedure=slug,
                state_code=state_code,
                quantity=parse_quantity(self.qty_var.get()),
                unit_price_usd=parse_price(self.price_var.get()),
                label=self.store.procedure_label(slug),
            )
            band = self.store.band(slug, state_code)
        except (QuoteError, DataError) as exc:
            messagebox.showwarning("Cannot add this line", str(exc), parent=self.master)
            return
        self.results.append(evaluate_line(line, band))
        self.price_var.set("")
        self.refresh_quote()

    def refresh_quote(self) -> None:
        """Redraw the quote table and the totals line."""
        for item in self.tree.get_children():
            self.tree.delete(item)
        for result in self.results:
            band = result.band
            self.tree.insert(
                "",
                "end",
                values=(
                    result.line.label or result.line.procedure,
                    result.line.state_code,
                    result.line.quantity,
                    format_money(result.line.unit_price_usd),
                    format_money(band.low_usd) if band else "",
                    format_money(band.avg_usd) if band else "",
                    format_money(band.high_usd) if band else "",
                    result.verdict,
                    format_money(result.diff_vs_avg_usd),
                    format_pct(result.pct_vs_avg),
                    (band.basis or "") if band else "",
                    band.confidence if band and band.confidence is not None else "",
                ),
            )
        if not self.results:
            self.totals_var.set("No line yet.")
            return
        summary = summarize_quote(self.results)
        self.totals_var.set(
            "Quote total %s  |  state-average reference %s  |  difference %s (%s)  "
            "|  %d below / %d in / %d above range"
            % (
                format_money(summary.quote_total_usd),
                format_money(summary.reference_total_usd),
                format_money(summary.diff_vs_avg_usd),
                format_pct(summary.pct_vs_avg),
                summary.n_below,
                summary.n_in,
                summary.n_above,
            )
        )

    def remove_selected(self) -> None:
        children = list(self.tree.get_children())
        for item in self.tree.selection():
            index = children.index(item)
            if 0 <= index < len(self.results):
                self.results.pop(index)
                children.pop(index)
        self.refresh_quote()

    def clear_quote(self) -> None:
        self.results = []
        self.refresh_quote()

    def _save_text(self, text: str, suggested: str, filetype) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.master,
            initialfile=suggested,
            defaultextension=filetype[1],
            filetypes=[filetype],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        messagebox.showinfo("Saved", "Written to %s" % path, parent=self.master)

    def export_csv(self) -> None:
        if not self.results:
            messagebox.showinfo("Nothing to export", "Add at least one line.", parent=self.master)
            return
        self._save_text(
            quote_to_csv(self.results, edition=self.store.edition()),
            "rdc-quote.csv",
            ("CSV file", ".csv"),
        )

    def export_report(self) -> None:
        if not self.results:
            messagebox.showinfo("Nothing to export", "Add at least one line.", parent=self.master)
            return
        self._save_text(
            quote_to_report(self.results, edition=self.store.edition()),
            "rdc-quote-report.txt",
            ("Text file", ".txt"),
        )

    # --------------------------------------------------------------- medicaid
    def _build_medicaid_tab(self) -> None:
        frame = ttk.Frame(self.notebook, padding=PAD)
        self.notebook.add(frame, text="Medicaid")

        bar = ttk.Frame(frame)
        bar.pack(fill="x")
        ttk.Label(bar, text="CDT code").pack(side="left")
        self.cdt_var = tk.StringVar()
        ttk.Combobox(
            bar,
            textvariable=self.cdt_var,
            values=[
                "%s - %s" % (c, self.medicaid_labels.get(c, ""))
                for c in self.store.medicaid_codes()
            ],
            state="readonly",
            width=42,
        ).pack(side="left", padx=PAD)
        ttk.Label(bar, text="State").pack(side="left")
        self.medicaid_state_var = tk.StringVar()
        ttk.Combobox(
            bar,
            textvariable=self.medicaid_state_var,
            values=sorted(self.state_labels),
            state="readonly",
            width=26,
        ).pack(side="left", padx=PAD)
        ttk.Button(bar, text="Look up", command=self.lookup_medicaid).pack(side="left")

        self.medicaid_text = tk.Text(frame, wrap="word", height=26)
        self.medicaid_text.pack(fill="both", expand=True, pady=(PAD, 0))
        self._set_text(
            self.medicaid_text,
            "Medicaid paid amounts per claim line (HHS T-MSIS) and published "
            "state fee-for-service rates.\nPaid amount is not a fee schedule and "
            "not a patient price.",
        )

    def lookup_medicaid(self) -> None:
        code = (self.cdt_var.get() or "").split(" - ")[0].strip()
        state_code = self.state_labels.get(self.medicaid_state_var.get())
        if not code or not state_code:
            messagebox.showwarning(
                "Incomplete", "Select a CDT code and a state.", parent=self.master
            )
            return
        try:
            doc = self.store.medicaid(code)
            entry = self.store.medicaid_state(code, state_code)
            fee_row = self.store.fee_index_row(code, state_code)
        except (QuoteError, DataError) as exc:
            messagebox.showwarning("Lookup failed", str(exc), parent=self.master)
            return

        national = doc.get("national") or {}
        cash = doc.get("cash_benchmark") or {}
        lines = [
            "%s - %s (%s)" % (code, doc.get("label", ""), state_code),
            "=" * 72,
        ]
        if entry is None:
            lines.append(
                "No published Medicaid figure for this state and code "
                "(HHS suppresses small cells; absence is not non-coverage)."
            )
        else:
            summary = medicaid_state_summary(entry)
            lines.extend(
                [
                    "Medicaid paid per claim line (%s): %s"
                    % (summary["period"], format_money(summary["paid_per_line_usd"])),
                    "Median published cell: %s   |   claim lines: %s   |   providers: %s"
                    % (
                        format_money(summary["median_cell_usd"]),
                        summary["lines"],
                        summary["n_providers"],
                    ),
                    "Confidence: %s/100   |   quality flag: %s"
                    % (summary["confidence"], summary["quality_flag"]),
                ]
            )
            if summary["nominal_suspected"]:
                lines.append(
                    "WARNING: %s"
                    % (summary["quality_evidence"] or "nominal paid amounts suspected")
                )
            if summary["official_fee_usd"] is not None:
                lines.append(
                    "Published state FFS fee: %s (effective %s)"
                    % (
                        format_money(summary["official_fee_usd"]),
                        summary["official_fee_effective"],
                    )
                )
                lines.append("Source: %s" % summary["official_fee_source"])
        lines.append("")
        lines.append(
            "National Medicaid paid per line: %s (%s claim lines, %s)"
            % (
                format_money(national.get("paid_per_line_wavg")),
                national.get("lines"),
                national.get("period"),
            )
        )
        if cash:
            ratio = cash_vs_medicaid_ratio(
                cash.get("national_avg_usd"),
                (entry or {}).get("latest", {}).get("paid_per_line_wavg")
                if entry
                else None,
            )
            lines.append(
                "Cash benchmark (%s): %s low / %s average / %s high"
                % (
                    cash.get("label"),
                    format_money(cash.get("national_low_usd")),
                    format_money(cash.get("national_avg_usd")),
                    format_money(cash.get("national_high_usd")),
                )
            )
            if ratio:
                lines.append(
                    "Cash average is %sx this state's Medicaid paid amount." % ratio
                )
        if fee_row is not None:
            lines.append("")
            lines.append("Medicaid Dental Fee Index 2026 (state FFS schedule)")
            lines.append(
                "  Status: %s   |   adult fee: %s   |   children fee: %s"
                % (
                    fee_row.get("status"),
                    format_money(fee_row.get("fee_usd")),
                    format_money(fee_row.get("fee_children_usd")),
                )
            )
            lines.append(
                "  Schedule date: %s   |   scope: %s   |   basis: %s"
                % (
                    fee_row.get("source_schedule_date"),
                    fee_row.get("schedule_scope"),
                    fee_row.get("rate_basis"),
                )
            )
            if fee_row.get("source_url"):
                lines.append("  Source: %s" % fee_row["source_url"])
        lines.append("")
        lines.append("Caveats")
        for caveat in doc.get("caveats", []):
            lines.append("  - %s" % caveat)
        lines.append("")
        lines.append(DISCLAIMER)
        self._set_text(self.medicaid_text, "\n".join(lines))

    # ------------------------------------------------------------------ state
    def _build_state_tab(self) -> None:
        frame = ttk.Frame(self.notebook, padding=PAD)
        self.notebook.add(frame, text="State")

        bar = ttk.Frame(frame)
        bar.pack(fill="x")
        ttk.Label(bar, text="State").pack(side="left")
        self.state_tab_var = tk.StringVar()
        ttk.Combobox(
            bar,
            textvariable=self.state_tab_var,
            values=sorted(self.state_labels),
            state="readonly",
            width=30,
        ).pack(side="left", padx=PAD)
        ttk.Button(bar, text="Show state", command=self.show_state).pack(side="left")

        self.state_summary_var = tk.StringVar(
            value="Restorative Cost Index, observed averages and the 12 procedure "
            "ranges for one state."
        )
        ttk.Label(frame, textvariable=self.state_summary_var, wraplength=950,
                  justify="left", padding=(0, PAD)).pack(anchor="w", fill="x")

        columns = ("procedure", "low", "avg", "high", "basis", "conf")
        headings = ("Procedure", "Low", "Average", "High", "Basis", "Conf.")
        self.state_tree = ttk.Treeview(
            frame, columns=columns, show="headings", height=14
        )
        for col, head in zip(columns, headings):
            self.state_tree.heading(col, text=head)
            self.state_tree.column(
                col, width=220 if col == "procedure" else 90,
                anchor="w" if col in ("procedure", "basis") else "e",
            )
        self.state_tree.pack(fill="both", expand=True)

    def show_state(self) -> None:
        code = self.state_labels.get(self.state_tab_var.get())
        if not code:
            messagebox.showwarning("Incomplete", "Select a state.", parent=self.master)
            return
        doc = self.store.state(code)
        rci = doc.get("restorative_cost_index") or {}
        medicaid = doc.get("medicaid") or {}
        self.state_summary_var.set(
            "%s (%s) - Restorative Cost Index %s (100 = national observed implant "
            "average). Dentists accepting Medicaid: %s%%. Adult dental coverage: %s."
            % (
                doc.get("state"),
                doc.get("code"),
                rci.get("value"),
                medicaid.get("pct_dentists_accepting"),
                medicaid.get("adult_dental_coverage_level"),
            )
        )
        for item in self.state_tree.get_children():
            self.state_tree.delete(item)
        for proc in doc.get("procedures", []):
            provenance = proc.get("provenance") or {}
            self.state_tree.insert(
                "",
                "end",
                values=(
                    proc.get("label"),
                    format_money(proc.get("low_usd")),
                    format_money(proc.get("avg_usd")),
                    format_money(proc.get("high_usd")),
                    proc.get("basis"),
                    provenance.get("confidence", ""),
                ),
            )

    # ------------------------------------------------------------------ about
    def _build_about_tab(self) -> None:
        frame = ttk.Frame(self.notebook, padding=PAD)
        self.notebook.add(frame, text="About")

        meta = self.store.meta()
        text = "\n".join(
            [
                "%s version %s" % (APP_NAME, __version__),
                "",
                "Offline desktop tool to review a dental treatment plan line by line",
                "against published state price ranges and Medicaid paid amounts.",
                "",
                DISCLAIMER,
                "Medicaid paid per claim line is not an allowed amount, not a fee",
                "schedule rate and not a patient price.",
                "",
                "Software licence: MIT.",
                "Data licence: %s - attribution required." % LICENSE,
                "Attribution: %s" % ATTRIBUTION,
                "DOI: %s" % DOI,
                "Methodology: %s" % meta.get("methodology", ""),
                "",
                "Data edition: %s (generated %s)"
                % (meta.get("edition"), meta.get("generated_at")),
                "Embedded data: %s" % self.store.data_dir,
                "Updated data would be read from: %s" % user_data_dir(),
                "",
                "No account, no telemetry, no tracking. The only network request the",
                "app can make is the data-edition check below, over HTTPS.",
            ]
        )
        self.about_text = tk.Text(frame, wrap="word", height=22)
        self.about_text.pack(fill="both", expand=True)
        self._set_text(self.about_text, text)

        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=(PAD, 0))
        ttk.Button(
            bar, text="Check for data update", command=self.check_update
        ).pack(side="left")
        self.update_var = tk.StringVar(value="Not checked. The app works fully offline.")
        ttk.Label(bar, textvariable=self.update_var, padding=(PAD, 0)).pack(side="left")

    def check_update(self) -> None:
        result = check_for_update(self.store)
        if not result["ok"]:
            self.update_var.set(
                "Check failed (%s). Embedded data kept." % result["error"]
            )
            return
        if result["update_available"]:
            self.update_var.set(
                "Edition %s is available (installed: %s). Download the current "
                "release from realdentalcosts.com."
                % (result["remote_edition"], result["local_edition"])
            )
        else:
            self.update_var.set(
                "Up to date (edition %s)." % result["local_edition"]
            )

    # ----------------------------------------------------------------- helper
    @staticmethod
    def _set_text(widget: tk.Text, content: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")


def create_app(master: tk.Misc, store: Optional[DataStore] = None) -> QuoteCheckerApp:
    """Build the interface inside an existing widget (used by tests)."""
    return QuoteCheckerApp(master, store=store)


def launch() -> int:
    """Open the main window. Returns a process exit code."""
    root = tk.Tk()
    try:
        create_app(root)
    except DataError as exc:
        root.withdraw()
        messagebox.showerror("Data error", str(exc))
        root.destroy()
        return 1
    root.mainloop()
    return 0
