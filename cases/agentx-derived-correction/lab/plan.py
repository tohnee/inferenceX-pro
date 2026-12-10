"""Render the read-only plan before applying any correction."""
import csv
import io
import json
from pathlib import Path
import sys


def csv_text(plan):
    rows=[]
    for entry in plan["entries"]:
        for field in entry["fields"]:
            rows.append(dict(point_id=entry["point_id"],field=field["field"],
                    action="replace" if field["before_present"] else "add",
                    before_present=field["before_present"],
                    before=field["before"] if field["before_present"] else "<absent>",
                    after=field["after"],**entry["binding"]))
    buf=io.StringIO()
    writer=csv.DictWriter(buf,fieldnames=rows[0].keys(),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


if __name__=="__main__":
    sys.stdout.write(csv_text(json.loads(Path(sys.argv[1]).read_text())))
