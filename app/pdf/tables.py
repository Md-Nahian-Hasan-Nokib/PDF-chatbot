"""Read the tables of the book with their rows and columns intact."""
import pymupdf

from app.pdf.text import is_bold, line_text


def parse_table(page, caption_block, join):
    """Return (rows, bbox). rows[0] is the header.

    The tables have horizontal rules but no vertical lines, so generic table
    finders guess the columns badly. Two facts make them easy to read:
      * columns are separated by a vertical strip of white space that no row crosses;
      * LaTeX writes cells one after another, row by row. A wrapped cell keeps
        writing in the same column. So a new row starts exactly when the writing
        position jumps back to the first column.
    """
    top = caption_block["bbox"][3]
    rules = sorted(
        (
            d["rect"]
            for d in page.get_drawings()
            if d["type"] == "s" and d["rect"].height < 0.5 and d["rect"].width > 150 and d["rect"].y0 > top
        ),
        key=lambda r: r.y0,
    )
    if len(rules) >= 3 and rules[2].y0 - rules[0].y0 < 300:
        head_top, middle, bottom = rules[0].y0, rules[1].y0, rules[2].y0
    else:  # the confusion matrix has a single rule under its header
        head_top, middle, bottom = top, rules[0].y0, rules[0].y0 + 32

    box = pymupdf.Rect(40, head_top, 470, bottom + 1)
    lines = [  # sort=False keeps the order in which LaTeX wrote the cells
        line
        for block in page.get_text("dict", clip=box, sort=False)["blocks"]
        for line in block.get("lines", [])
        if line_text(line).strip()
    ]
    upright = [line for line in lines if line["dir"][0] > 0.9]
    side_title = "".join(line_text(line) for line in lines if line["dir"][0] <= 0.9).strip()  # rotated "Actual"

    body_lines = [line for line in upright if line["bbox"][1] > middle - 2]
    columns = []
    for x0, x1 in sorted((line["bbox"][0], line["bbox"][2]) for line in body_lines):
        if columns and x0 < columns[-1][1] + 3:
            columns[-1][1] = max(columns[-1][1], x1)
        else:
            columns.append([x0, x1])

    def column_of(line):
        centre = (line["bbox"][0] + line["bbox"][2]) / 2
        return min(range(len(columns)), key=lambda i: max(columns[i][0] - centre, centre - columns[i][1], 0))

    header, top_title = [""] * len(columns), ""
    head_lines = [line for line in upright if line not in body_lines]
    head_columns = [column_of(line) for line in head_lines]
    for i in range(len(head_lines) - 2, -1, -1):
        # Justified text can push a word ("Scales   to") towards the next column. Cells are
        # written left to right, so a word can never lie to the right of the one after it.
        head_columns[i] = min(head_columns[i], head_columns[i + 1])
    for line, col in zip(head_lines, head_columns):
        if is_bold(line["spans"][0]):  # a title that spans all columns: "Predicted"
            top_title = line_text(line).strip() + " "
        else:
            header[col] += "\n" + line_text(line)
    header = [top_title + name if name else name for name in header]

    rows, previous = [], None
    for line in body_lines:
        col = column_of(line)
        if previous is None or (col == 0 and previous != 0):
            rows.append([""] * len(columns))
        rows[-1][col] += "\n" + line_text(line)
        previous = col

    if side_title:
        for row in rows:
            row[0] = f"{side_title} {row[0]}"
    rows = [[join(cell) for cell in row] for row in [header] + rows]
    return rows, (40, caption_block["bbox"][1] - 4, 470, bottom + 6)


def table_to_text(label, caption, rows):
    """Markdown grid for people, plus one sentence per row for search and the LLM.

    In the sentence every value carries its column name, so "slow" can never be
    separated from "Scales to big data".
    """
    header, body = rows[0], rows[1:]
    grid = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    grid += ["| " + " | ".join(row) + " |" for row in body]
    sentences = []
    for row in body:
        first = f"{header[0]} = {row[0]}; " if header[0] else f"{row[0]}: "
        sentences.append("- " + first + "; ".join(f"{name} = {value}" for name, value in zip(header[1:], row[1:])))
    return f"{label}. {caption}\n" + "\n".join(grid) + "\nRow by row:\n" + "\n".join(sentences)
