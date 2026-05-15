# export.py
import csv
from tkinter import filedialog, messagebox
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table
from reportlab.lib.styles import getSampleStyleSheet

def export_csv(analysis_results):
    if not analysis_results:
        messagebox.showinfo("Export CSV", "No analysis results available.")
        return
    path = filedialog.asksaveasfilename(defaultextension=".csv",
                                        filetypes=[("CSV files","*.csv")])
    if not path:
        return
    try:
        with open(path, "w", newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(["Type","Key","Value"])
            writer.writerow(["TotalSize","", analysis_results.get("total_size",0)])
            writer.writerow([])
            writer.writerow(["DuplicateGroup","Path","Size"])
            for g in analysis_results.get("duplicate_groups", []):
                for p in g.get("paths", []):
                    writer.writerow([g.get("hash"), p, g.get("size")])
            writer.writerow([])
            writer.writerow(["EmptyFolder"])
            for ef in analysis_results.get("empty_folders", []):
                writer.writerow([ef])
        messagebox.showinfo("Export CSV", f"Analysis exported to {path}")
    except Exception as e:
        messagebox.showerror("Export CSV failed", str(e))

def export_pdf(analysis_results, title="Workspace Analysis"):
    if not analysis_results:
        messagebox.showinfo("Export PDF", "No analysis results available.")
        return
    path = filedialog.asksaveasfilename(defaultextension=".pdf",
                                        filetypes=[("PDF files","*.pdf")])
    if not path:
        return
    try:
        doc = SimpleDocTemplate(path)
        styles = getSampleStyleSheet()
        elems = [Paragraph(title, styles['Title']), Spacer(1,12)]
        table_data = [["Path","Size"]]
        for g in analysis_results.get("duplicate_groups", []):
            for p in g.get("paths", []):
                table_data.append([p, str(g.get("size",0))])
        elems.append(Table(table_data))
        doc.build(elems)
        messagebox.showinfo("Export PDF", f"Analysis exported to {path}")
    except Exception as e:
        messagebox.showerror("Export PDF failed", str(e))
