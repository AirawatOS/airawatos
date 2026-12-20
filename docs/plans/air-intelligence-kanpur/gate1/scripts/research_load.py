import sys, openpyxl, pandas as pd
src, out = sys.argv[1], sys.argv[2]
wb = openpyxl.load_workbook(src, read_only=True)
for ws in wb.worksheets:
    rows = list(ws.iter_rows(values_only=True)); df = pd.DataFrame(rows[1:], columns=rows[0])
    name = ws.title.lower().replace(" ", "_"); df.to_pickle(f"{out}/research_{name}.pkl"); print(name, df.shape)
