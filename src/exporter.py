from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .cleaner import build_statistics
from .config import config
from .logger import get_logger
from .utils import timestamped_filename

logger = get_logger(__name__)


def export_csv(df: pd.DataFrame, name_prefix: str = "dataminer_report") -> Path:
    path = config.csv_dir / timestamped_filename(name_prefix, "csv")
    df.to_csv(path, index=False, encoding="utf-8-sig")
    logger.info("CSV report exported to %s", path)
    return path


def export_excel(df: pd.DataFrame, name_prefix: str = "dataminer_report", duplicates_removed: int = 0) -> Path:
    path = config.reports_dir / timestamped_filename(name_prefix, "xlsx")
    stats = build_statistics(df, duplicates_removed)

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Products")
        pd.DataFrame([stats]).to_excel(writer, index=False, sheet_name="Summary")

        workbook = writer.book
        products_ws = workbook["Products"]
        summary_ws = workbook["Summary"]
        _style_products_sheet(products_ws)
        _style_summary_sheet(summary_ws)
        _add_category_chart(workbook, df)

    logger.info("Excel report exported to %s", path)
    return path


def _style_products_sheet(ws) -> None:
    header_fill = PatternFill("solid", fgColor="1E293B")
    header_font = Font(color="FFFFFF", bold=True)
    border = Border(bottom=Side(style="thin", color="CBD5E1"))

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
        cell.border = border

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    if ws.max_row >= 2 and ws.max_column >= 1:
        table = Table(displayName="ProductsTable", ref=ws.dimensions)
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        ws.add_table(table)

    _autosize_columns(ws)


def _style_summary_sheet(ws) -> None:
    fill = PatternFill("solid", fgColor="3B82F6")
    font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font
    _autosize_columns(ws)


def _add_category_chart(workbook, df: pd.DataFrame) -> None:
    if df.empty or "category" not in df.columns:
        return

    chart_ws = workbook.create_sheet("Charts")
    counts = df["category"].replace("", "General").value_counts().reset_index()
    counts.columns = ["Category", "Count"]

    chart_ws.append(["Category", "Count"])
    for row in counts.itertuples(index=False):
        chart_ws.append(list(row))

    chart = BarChart()
    chart.title = "Products by Category"
    chart.y_axis.title = "Products"
    chart.x_axis.title = "Category"
    data = Reference(chart_ws, min_col=2, min_row=1, max_row=chart_ws.max_row)
    cats = Reference(chart_ws, min_col=1, min_row=2, max_row=chart_ws.max_row)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.height = 7
    chart.width = 16
    chart_ws.add_chart(chart, "D2")
    _autosize_columns(chart_ws)


def _autosize_columns(ws) -> None:
    for column_cells in ws.columns:
        max_length = 0
        column_letter = get_column_letter(column_cells[0].column)
        for cell in column_cells:
            if cell.value is not None:
                max_length = max(max_length, len(str(cell.value)))
        ws.column_dimensions[column_letter].width = min(max(max_length + 2, 12), 60)
